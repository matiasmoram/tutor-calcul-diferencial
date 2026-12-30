from core.course.domain.entities.course import Course
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.ports import PregeneratedMistakeStore, ReferenceHasher
from core.mistakes.domain.services.authored_document import ORIGIN, sheet_documents
from core.mistakes.domain.values.mistake_source import ProblemSource
from core.shared.domain.clock import Clock


class AuthoredDocumentsImporter:
    """Writes the "troba l'error" documents a solution sheet gives by itself, with no model, in place of those it gave
    before. Those written or reviewed otherwise stay."""

    def __init__(
        self, course: Course, store: PregeneratedMistakeStore, references: ReferenceHasher, clock: Clock
    ) -> None:
        self._course = course
        self._store = store
        self._references = references
        self._clock = clock

    async def replace(self, exercise_id: str) -> list[PartedMistakeExercise]:
        """The documents written. Why the sheet cannot give the others is `sheet_documents(...).problems`, to be
        checked before."""
        source = ProblemSource.of(self._course, self._course.exercise(exercise_id))
        for old in self._store.of_source(exercise_id):
            if old.verification.origin == ORIGIN:
                self._store.delete(old)
        given = sheet_documents(source, self._clock.now(), self._references.reference_hash(source))
        for document in given.documents:
            self._store.save(document)
        return given.documents
