from collections.abc import Iterable

from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.services.graph_builder import TextReader
from core.shared.domain.ids import TheoryItemId


class BrokenResult(BaseModel):
    """A result that a mistake of a sheet breaks, and the question the sheet asks to see it."""

    item: TheoryItemId
    question: str


class SheetMistakes:
    """What the common mistakes of a sheet break, when their own words name it."""

    def __init__(self, course: Course, reader: TextReader) -> None:
        self._course = course
        self._reader = reader

    def broken_by(self, exercise: Exercise, mistake_ids: Iterable[str]) -> list[BrokenResult]:
        """One per result, for the mistakes that name exactly one."""
        found: dict[TheoryItemId, BrokenResult] = {}
        for mistake_id in mistake_ids:
            if mistake_id not in exercise.mistake_ids:
                continue
            mistake = exercise.mistake(mistake_id)
            text = f"{mistake.description}\n{mistake.question}"
            mentions = self._reader.mentions(text, exercise.topic, self._reader.end_of_topic(exercise.topic))
            cited = {m.item_id for m in mentions if m.layer == "cita"}
            if len(cited) == 1:
                [item] = cited
                found.setdefault(item, BrokenResult(item=item, question=mistake.question.strip()))
        return list(found.values())
