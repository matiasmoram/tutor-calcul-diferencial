from collections import defaultdict

from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.ports import PregeneratedQuizSource
from core.quizzes.domain.repository import QuizRepository
from core.quizzes.domain.values.difficulty import Difficulty


class PregeneratedImporter:
    """Loads the quizzes generated offline into the store (idempotent: same id, same row)."""

    def __init__(self, source: PregeneratedQuizSource, quizzes: QuizRepository) -> None:
        self._source = source
        self._quizzes = quizzes

    async def import_all(self) -> int:
        quizzes = self._source.load_all()
        for quiz in quizzes:
            await self._quizzes.save(quiz)
        return len(quizzes)

    async def import_missing(self) -> int:
        """Only the quizzes whose id is not stored: a query per source and difficulty, a write per missing one. Counting
        rows instead would let the quizzes generated at run time hide new files forever."""
        by_group: dict[tuple[str, Difficulty], list[Quiz]] = defaultdict(list)
        for quiz in self._source.load_all():
            by_group[quiz.source_id, quiz.difficulty].append(quiz)
        missing: list[Quiz] = []
        for group, quizzes in by_group.items():
            stored = {q.id for q in await self._quizzes.of_source(*group)}
            missing += [q for q in quizzes if q.id not in stored]
        for quiz in missing:
            await self._quizzes.save(quiz)
        return len(missing)
