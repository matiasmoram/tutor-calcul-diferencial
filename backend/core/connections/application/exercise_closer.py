from collections.abc import Mapping

from pydantic import BaseModel

from core.connections.application.connection_finder import ConnectionFinder
from core.connections.domain.entities.broken_results import BrokenResult, BrokenResults
from core.connections.domain.entities.material import Onward
from core.course.domain.entities.exercise import Exercise

MAX_BROKEN = 2  # named at the end


class Closing(BaseModel):
    """What a student gets with an exercise closed with the tutor."""

    broken: list[BrokenResult]  # by the mistakes they made on the way
    onward: Onward


class ExerciseCloser:
    def __init__(self, broken: BrokenResults, finder: ConnectionFinder) -> None:
        self._broken = broken
        self._finder = finder

    async def close(self, exercise: Exercise, mistakes_seen: Mapping[str, int]) -> Closing:
        """`mistakes_seen`: how many times the tutor questioned each mistake of the sheet."""
        most_repeated_first = sorted(mistakes_seen, key=lambda m: -mistakes_seen[m])
        broken = self._broken.by(exercise, most_repeated_first)[:MAX_BROKEN]
        connections = await self._finder.now()
        return Closing(broken=broken, onward=connections.after_exercise(exercise.id, [b.item for b in broken]))
