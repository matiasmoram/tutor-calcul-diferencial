from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.mistakes.application.annotations_grader import AnnotationsGrading
from core.mistakes.application.part_annotations_grader import PartGradingOutcome, part_outcome
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import MistakeDocument, PartedMistakeExercise
from core.mistakes.domain.exceptions import MistakeSessionNotFoundException
from core.mistakes.domain.repository import AskedHintRepository, MistakeExerciseRepository, MistakeSessionRepository
from core.mistakes.domain.services.shown_hints import shown_hints
from core.mistakes.domain.values.asked_hint import AskedHint
from core.mistakes.domain.values.mistake_work import MistakeWork
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner


class ReviewedDocument(BaseModel):
    annotations: list[Annotation]
    outcome: AnnotationsGrading


class ReviewedPart(BaseModel):
    annotations: list[Annotation]
    outcome: PartGradingOutcome  # as it was when the part was graded


class ResumedMistakeSession(BaseModel):
    session: MistakeSession
    document: MistakeDocument  # of the session's layout
    reviewed: ReviewedDocument | None  # "sencer", once graded
    reviewed_parts: list[ReviewedPart]  # "per_parts", in the order of the review
    hints: dict[int, list[AskedHint]]  # of each hinted part, oldest first


class MistakeSessionResumer:
    """A session as its student left it, so that a reload goes on with the same document instead of another one. It
    shows nothing the student has not been shown: the corrections of what is graded and the hints asked for."""

    def __init__(
        self,
        course: Course,
        sessions: MistakeSessionRepository,
        exercises: MistakeExerciseRepository,
        hints: AskedHintRepository,
    ) -> None:
        self._course = course
        self._sessions = sessions
        self._exercises = exercises
        self._hints = hints

    async def resume(self, session_id: SessionId, requester: SessionOwner | None = None) -> ResumedMistakeSession:
        work = await self._sessions.work_of(session_id)
        session = work.session
        if not session.belongs_to(requester):
            raise MistakeSessionNotFoundException(session_id)
        document = await self._exercises.get(session.exercise_id)
        parted = document if isinstance(document, PartedMistakeExercise) else None
        return ResumedMistakeSession(
            session=session,
            document=document,
            reviewed=self._reviewed(work),
            reviewed_parts=self._reviewed_parts(work, parted) if parted else [],
            hints=shown_hints(session, parted, await self._hints.of_session(session_id)) if parted else {},
        )

    def _reviewed(self, work: MistakeWork) -> ReviewedDocument | None:
        whole = next((s for s in work.submissions if s.part is None), None)
        if whole is None:
            return None
        return ReviewedDocument(
            annotations=whole.annotations, outcome=AnnotationsGrading.of(self._course, work.session, whole.grading)
        )

    def _reviewed_parts(self, work: MistakeWork, document: PartedMistakeExercise) -> list[ReviewedPart]:
        annotations = {s.part: s.annotations for s in work.submissions}
        gradings = work.session.part_gradings
        return [
            ReviewedPart(
                annotations=annotations[graded.part],
                outcome=part_outcome(
                    self._course, work.session.model_copy(update={"part_gradings": gradings[:n]}), document, graded
                ),
            )
            for n, graded in enumerate(gradings, 1)
        ]
