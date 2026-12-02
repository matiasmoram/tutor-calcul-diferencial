from collections.abc import Sequence
from typing import Protocol

from core.course.domain.entities.theory_item import TheoryItem
from core.quizzes.domain.entities.grading import StudentCheck
from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.values.drafts import BatchRequest, StatementDraft, WrittenBatch
from core.quizzes.domain.values.grading_inputs import AnsweredStatement, GradedAnswer, StudentClaims
from core.quizzes.domain.values.quiz_source import QuizSource
from core.quizzes.domain.values.verification import AuditReviews, SolverAnswers
from core.shared.math.sympy_checks import CheckResult, MathCheck


class QuizWriter(Protocol):
    """Proposes a batch of statements about the source, each with verdict, model solution, hint and checks."""

    async def write(self, source: QuizSource, request: BatchRequest) -> WrittenBatch: ...


class BlindSolver(Protocol):
    """Decides each statement true or false on its own: it never sees the declared verdicts or solutions."""

    async def solve(self, source: QuizSource, drafts: Sequence[StatementDraft]) -> SolverAnswers: ...


class QuizAuditor(Protocol):
    """Reviews the model solutions, the cited theory and the hints of each statement."""

    async def audit(self, source: QuizSource, drafts: Sequence[StatementDraft]) -> AuditReviews: ...


class AnswerGrader(Protocol):
    """Judges one justification against its statement's model solution and quotes the key ideas it contains. One
    answer per call: a grader that sees several credits an answer with the ideas of its neighbours. `theory`: the
    items of the notes the judgement may need."""

    async def grade(self, answered: AnsweredStatement, theory: Sequence[TheoryItem]) -> GradedAnswer: ...


class ClaimExtractor(Protocol):
    """Transcribes the student's concrete computations as sympy checks. Never sees verdicts or solutions."""

    async def extract(self, answered: Sequence[AnsweredStatement]) -> list[StudentClaims]: ...


class CheckEvaluator(Protocol):
    """Runs sympy checks. Synchronous and CPU-bound: callers run it in a worker thread."""

    def evaluate(self, checks: Sequence[MathCheck]) -> list[CheckResult]: ...

    def faithful(self, claims: Sequence[StudentCheck]) -> list[bool]:
        """`scoring.faithful` of each claim under the same deadline (it parses and compares student-written values,
        which can take forever); a claim without a verdict by then is not faithful."""
        ...


class PregeneratedQuizSource(Protocol):
    """Quizzes generated offline (the seed of the quiz store)."""

    def load_all(self) -> list[Quiz]: ...
