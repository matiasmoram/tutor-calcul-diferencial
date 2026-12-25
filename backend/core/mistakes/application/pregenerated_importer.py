from collections import defaultdict

from core.mistakes.domain.entities.parted_mistake_exercise import MistakeDocument
from core.mistakes.domain.ports import PregeneratedMistakeSource
from core.mistakes.domain.repository import MistakeExerciseRepository
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.layout import Layout


class PregeneratedImporter:
    """Loads the documents generated offline into the database (idempotent: same id, same row)."""

    def __init__(self, source: PregeneratedMistakeSource, exercises: MistakeExerciseRepository) -> None:
        self._source = source
        self._exercises = exercises

    async def import_all(self) -> int:
        documents = self._source.load_all()
        for exercise in documents:
            await self._exercises.save(exercise)
        return len(documents)

    async def import_missing(self) -> int:
        """Only the documents whose id is not stored: a query per source, difficulty and layout, a write per missing
        one. Counting rows instead would let the documents generated at run time hide new files forever."""
        by_group: dict[tuple[str, Difficulty, Layout], list[MistakeDocument]] = defaultdict(list)
        for document in self._source.load_all():
            by_group[document.source_id, document.difficulty, document.layout].append(document)
        missing: list[MistakeDocument] = []
        for group, documents in by_group.items():
            stored = {e.id for e in await self._exercises.of_source(*group)}
            missing += [d for d in documents if d.id not in stored]
        for document in missing:
            await self._exercises.save(document)
        return len(missing)
