import asyncio
from contextlib import AbstractAsyncContextManager, nullcontext

from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.course.domain.entities.theory_item import TheoryItem
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_exercise import MistakeExercise
from core.mistakes.domain.entities.mistake_grading import MistakeGrading
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.exceptions import (
    GradingInProgressException,
    MistakeGradingTimeoutException,
    MistakeLayoutMismatchException,
    MistakeSessionAlreadyGradedException,
    MistakeSessionNotFoundException,
)
from core.mistakes.domain.ports import AnnotationGrader
from core.mistakes.domain.repository import MistakeExerciseRepository, MistakeSessionRepository
from core.mistakes.domain.services.grading import check_annotations, grade, locate_annotations
from core.mistakes.domain.services.sources import source_of
from core.mistakes.domain.values.grading_claim import GRADING_CLAIM_TIMEOUT_S, GRADING_DEADLINE_S
from core.mistakes.domain.values.mistake_source import TheorySource
from core.shared.domain.clock import Clock
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.call_scope import call_scope


class AnnotationsGrading(BaseModel):
    grading: MistakeGrading
    # Theory documents: the original item of the notes, revealed with the grading.
    original: TheoryItem | None

    @classmethod
    def of(cls, course: Course, session: MistakeSession, grading: MistakeGrading) -> "AnnotationsGrading":
        source = source_of(course, session.source_kind, session.source_id)
        return cls(grading=grading, original=source.item if isinstance(source, TheorySource) else None)


class AnnotationsGrader:
    """Grades a "sencer" session's annotations once; later submissions get the stored result. Per-parts sessions
    are graded part by part (PartAnnotationsGrader). `use` is held by a new grading, from before its model call until it
    is stored."""

    def __init__(
        self,
        course: Course,
        sessions: MistakeSessionRepository,
        exercises: MistakeExerciseRepository,
        grader: AnnotationGrader,
        clock: Clock,
        use: AbstractAsyncContextManager[None] | None = None,
    ) -> None:
        self._course = course
        self._sessions = sessions
        self._exercises = exercises
        self._grader = grader
        self._clock = clock
        self._use = use or nullcontext()

    async def grade(
        self, session_id: SessionId, annotations: list[Annotation], requester: SessionOwner | None = None
    ) -> AnnotationsGrading:
        check_annotations(annotations)
        session = await self._sessions.get(session_id)
        if not session.belongs_to(requester):
            raise MistakeSessionNotFoundException(session_id)
        if session.layout != "sencer":
            raise MistakeLayoutMismatchException(session_id, session.layout)
        if session.grading is not None:
            return AnnotationsGrading.of(self._course, session, session.grading)
        claimed_at = self._clock.now()
        if not await self._sessions.claim_grading(session_id, claimed_at, claimed_at - GRADING_CLAIM_TIMEOUT_S):
            return await self._stored_outcome(session_id)
        deadline = asyncio.timeout(GRADING_DEADLINE_S)
        try:
            async with deadline, self._use:
                grading = await self._grade(session, annotations)
                await self._sessions.save_grading(session_id, annotations, grading, self._clock.now())
        except MistakeSessionAlreadyGradedException:
            # Our claim went stale and was taken over, and the other grading was stored first: it stands.
            return await self._stored_outcome(session_id)
        except TimeoutError:
            if deadline.expired():
                raise MistakeGradingTimeoutException(session_id) from None
            raise
        finally:
            await self._sessions.release_grading(session_id, claimed_at)
        return AnnotationsGrading.of(self._course, session, grading)

    async def _stored_outcome(self, session_id: SessionId) -> AnnotationsGrading:
        """The grading another submission stored; GradingInProgressException while it is still running."""
        session = await self._sessions.get(session_id)
        if session.grading is None:
            raise GradingInProgressException()
        return AnnotationsGrading.of(self._course, session, session.grading)

    async def _grade(self, session: MistakeSession, annotations: list[Annotation]) -> MistakeGrading:
        exercise = await self._exercises.get(session.exercise_id)
        if not isinstance(exercise, MistakeExercise):
            raise MistakeLayoutMismatchException(session.id, exercise.layout)
        source = source_of(self._course, session.source_kind, session.source_id)
        located = locate_annotations(exercise, annotations)
        if not located:
            return grade(exercise, located, None, None)
        with call_scope(session.id):
            report, call = await self._grader.grade(source, exercise, located)
        return grade(exercise, located, report, call)
