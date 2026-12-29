import asyncio
from collections.abc import Collection, Sequence
from contextlib import AbstractAsyncContextManager, nullcontext

from loguru import logger
from pydantic import BaseModel, Field

from core.course.domain.entities.course import Course
from core.quizzes.domain.entities.grading import Answer, QuizGrading, StudentCheck
from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.entities.quiz_session import QuizSession
from core.quizzes.domain.exceptions import (
    ConcurrentQuizGradingException,
    QuizGradingTimeoutException,
    QuizSessionNotFoundException,
)
from core.quizzes.domain.ports import AnswerGrader, CheckEvaluator, ClaimExtractor
from core.quizzes.domain.repository import QuizRepository, QuizSessionRepository
from core.quizzes.domain.services.grading_scope import grading_theory, may_state_computation, needs_grader
from core.quizzes.domain.services.scoring import MAX_STUDENT_CHECKS, grade_quiz, quoted_claims
from core.quizzes.domain.services.sources import quiz_source
from core.quizzes.domain.values.grading_claim import GRADING_CLAIM_TIMEOUT_S, GRADING_DEADLINE_S
from core.quizzes.domain.values.grading_inputs import AnsweredStatement, GradedAnswer, StudentClaims
from core.quizzes.domain.values.quiz_source import QuizSource
from core.shared.domain.clock import Clock
from core.shared.domain.exceptions import DomainException
from core.shared.domain.ids import SessionId
from core.shared.domain.model_usage import ModelUsage
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.call_scope import call_scope

# Calls of one grading in flight at once: a class submitting together must not hit the provider's rate limit.
MAX_PARALLEL_CALLS = 4


class AnswersGraderInput(BaseModel):
    answers: list[Answer] = Field(max_length=20)


class AnswersGrader:
    """Grades a quiz once: the result reveals every verdict and solution, so a second submission gets the first
    result back. The grader LLM judges each written justification in a call of its own, in parallel with a
    transcriber of the student's computations; sympy checks those computations; code decides the score. `use` is
    held by a new grading, until it is stored."""

    def __init__(
        self,
        course: Course,
        sessions: QuizSessionRepository,
        quizzes: QuizRepository,
        grader: AnswerGrader,
        extractor: ClaimExtractor,
        checks: CheckEvaluator,
        clock: Clock,
        use: AbstractAsyncContextManager[None] | None = None,
    ) -> None:
        self._course = course
        self._sessions = sessions
        self._quizzes = quizzes
        self._grader = grader
        self._extractor = extractor
        self._checks = checks
        self._clock = clock
        self._use = use or nullcontext()

    async def grade(
        self, session_id: SessionId, request: AnswersGraderInput, requester: SessionOwner | None = None
    ) -> QuizGrading:
        session = await self._owned(session_id, requester)
        if session.submission is not None:
            return session.submission.result
        # A second submission while the first is being graded is refused before any model is called.
        claimed_at = self._clock.now()
        if not await self._sessions.claim_grading(session_id, claimed_at, claimed_at - GRADING_CLAIM_TIMEOUT_S):
            return await self._stored_result(session_id)
        deadline = asyncio.timeout(GRADING_DEADLINE_S)
        try:
            async with deadline, self._use:
                # Read again under the claim: the hints used up to now are the ones the grading counts (the claim
                # also stops new hints, so the save below cannot conflict with one).
                session = await self._sessions.get(session_id)
                quiz = await self._quizzes.get(session.quiz_id)
                source = quiz_source(self._course, session.source_id)
                with call_scope(session.id):
                    result = await self.grade_answers(source, quiz, request.answers, set(session.hints_used))
                session.submit(request.answers, result, self._clock.now())
                await self._sessions.save(session)
        except ConcurrentQuizGradingException:
            # Our claim went stale and was taken over, and the other grading was stored first: it stands.
            return await self._stored_result(session_id)
        except TimeoutError:
            if deadline.expired():
                raise QuizGradingTimeoutException(session_id) from None
            raise
        finally:
            await self._sessions.release_grading(session_id, claimed_at)
        return result

    async def _owned(self, session_id: SessionId, requester: SessionOwner | None) -> QuizSession:
        session = await self._sessions.get(session_id)
        if not session.belongs_to(requester):
            raise QuizSessionNotFoundException(session_id)
        return session

    async def _stored_result(self, session_id: SessionId) -> QuizGrading:
        """The grading another submission stored; ConcurrentQuizGradingException while it is still running."""
        session = await self._sessions.get(session_id)
        if session.submission is None:
            raise ConcurrentQuizGradingException(session_id)
        return session.submission.result

    async def cited_theory(self, session_id: SessionId, requester: SessionOwner | None = None) -> set[str]:
        """Items of the notes the session's solutions cite (shown with the grading)."""
        session = await self._owned(session_id, requester)
        return (await self._quizzes.get(session.quiz_id)).cited_theory()

    async def grade_answers(
        self, source: QuizSource, quiz: Quiz, answers: Sequence[Answer], hints: Collection[str]
    ) -> QuizGrading:
        by_id = {a.statement_id: a for a in answers if quiz.has_statement(a.statement_id)}
        answered = [
            AnsweredStatement(statement=s, answer=by_id[s.id])
            for s in quiz.statements
            if s.id in by_id and by_id[s.id].verdict
        ]
        justified = [a for a in answered if needs_grader(a.answer)]
        graded, claims = await self._judge(source, justified)
        transcribed = {c.statement_id: c.checks for c in claims}
        checked = await asyncio.to_thread(self._check_claims, justified, transcribed)
        evaluations = {k: g.evaluation for k, g in graded.items()}
        call = ModelUsage.total([g.call for g in graded.values()])
        return grade_quiz(quiz, by_id, hints, evaluations, checked, call)

    async def _judge(
        self, source: QuizSource, justified: Sequence[AnsweredStatement]
    ) -> tuple[dict[str, GradedAnswer], list[StudentClaims]]:
        """Every model call of the grading. One grader call that fails fails them all: a statement without a
        judgement would count as one the student did not justify."""
        slots = asyncio.Semaphore(MAX_PARALLEL_CALLS)

        async def judge(answered: AnsweredStatement) -> GradedAnswer:
            async with slots:
                return await self._grader.grade(answered, grading_theory(self._course, source.topic, answered))

        try:
            async with asyncio.TaskGroup() as group:
                judging = {a.statement.id: group.create_task(judge(a)) for a in justified}
                extracting = group.create_task(self._extract([a for a in justified if may_state_computation(a.answer)]))
        except ExceptionGroup as e:
            # The other calls were cancelled: the first failure is the grading's.
            raise e.exceptions[0] from None
        return {k: t.result() for k, t in judging.items()}, extracting.result()

    async def _extract(self, answered: Sequence[AnsweredStatement]) -> list[StudentClaims]:
        """The transcription is optional: when it fails the grading goes on without student checks (it can only
        lower a grade), instead of throwing away the grader call already paid for."""
        if not answered:
            return []
        try:
            return await self._extractor.extract(answered)
        except DomainException as e:  # the port's failures (a failed model call)
            logger.warning("quiz grading without student checks: transcription failed ({})", e)
            return []

    def _check_claims(
        self, answered: Sequence[AnsweredStatement], transcribed: dict[str, list[StudentCheck]]
    ) -> dict[str, list[StudentCheck]]:
        """The student's own claims, checked by sympy in one batch: only those whose quote is in the answer and
        whose value is one the quote states (decided in the sympy workers too: a claim that times out is dropped)."""
        quoted = [quoted_claims(transcribed.get(a.statement.id, []), a.answer.justification) for a in answered]
        verdicts = iter(self._checks.faithful([c for cs in quoted for c in cs]))
        kept = [[c for c in cs if next(verdicts)][:MAX_STUDENT_CHECKS] for cs in quoted]
        results = iter(self._checks.evaluate([c for cs in kept for c in cs]))
        return {
            a.statement.id: [c.with_result(next(results)) for c in cs] for a, cs in zip(answered, kept, strict=True)
        }
