from collections.abc import Mapping

from pydantic import BaseModel

from core.connections.application.connection_finder import ConnectionFinder
from core.connections.domain.services.connections import MAX_STEPS
from core.connections.domain.values.next_step import NextStep
from core.course.domain.entities.exercise import Exercise
from core.course.domain.services.sheet_mistakes import BrokenResult, SheetMistakes


class Closing(BaseModel):
    """What a student gets with an exercise closed with the tutor."""

    broken: list[BrokenResult]  # by the mistakes they made on the way
    steps: list[NextStep]


class ExerciseCloser:
    def __init__(self, mistakes: SheetMistakes, finder: ConnectionFinder) -> None:
        self._mistakes = mistakes
        self._finder = finder

    async def close(self, exercise: Exercise, mistakes_seen: Mapping[str, int]) -> Closing:
        """`mistakes_seen`: how many times the tutor questioned each mistake of the sheet."""
        most_repeated_first = sorted(mistakes_seen, key=lambda m: -mistakes_seen[m])
        broken = self._mistakes.broken_by(exercise, most_repeated_first)[:MAX_STEPS]
        connections = await self._finder.now()
        return Closing(broken=broken, steps=connections.after_exercise(exercise.id, [b.item for b in broken]))
