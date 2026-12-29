"""What each mistake breaks, read one by one by a person (`backend/connexions/trencats.yaml`). What is not there is not
known, and nothing is said: a result named by a mistake may be only the way to check it."""

from collections.abc import Iterable, Mapping
from typing import Literal

from pydantic import BaseModel, Field

from core.connections.domain.exceptions import InvalidBrokenResultsException
from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.shared.domain.ids import TheoryItemId

# Contract values, that the web says in words (Catalan).
Twist = Literal["reciproc", "hipotesi", "massa", "quantificadors", "fora"]


class BrokenResult(BaseModel):
    """A result that a mistake of a sheet breaks, and the question the sheet asks to see it."""

    item: TheoryItemId
    question: str


class Contradiction(BaseModel):
    """The result that a false statement twists and, if one sentence can say it, how."""

    item: TheoryItemId
    twist: Twist | None = None


class BrokenResults(BaseModel):
    sheets: Mapping[str, Mapping[str, TheoryItemId]] = Field(default_factory=dict)  # exercise -> mistake -> result
    statements: Mapping[str, Mapping[str, Contradiction]] = Field(default_factory=dict)  # quiz -> statement
    # {"exercise/mistake" or "quiz/statement": the hash of its text when it was read}. A test compares them.
    read: Mapping[str, str] = Field(default_factory=dict)

    def check(self, course: Course) -> None:
        """Every exercise, mistake and result exists."""
        items = {i for ms in self.sheets.values() for i in ms.values()}
        items |= {c.item for ss in self.statements.values() for c in ss.values()}
        wrong = sorted(items - set(course.theory)) + [
            f"{e}/{m}"
            for e, ms in self.sheets.items()
            for m in ms
            if e not in course.exercises or m not in course.exercises[e].mistake_ids
        ]
        if wrong:
            raise InvalidBrokenResultsException(", ".join(wrong))

    def by(self, exercise: Exercise, mistake_ids: Iterable[str]) -> list[BrokenResult]:
        """By those mistakes of the exercise, once for each result."""
        known = self.sheets.get(exercise.id, {})
        found: dict[TheoryItemId, BrokenResult] = {}
        for m in mistake_ids:
            if m in known:
                question = exercise.mistake(m).question.strip()
                found.setdefault(known[m], BrokenResult(item=known[m], question=question))
        return list(found.values())

    def in_quiz(self, quiz_id: str) -> Mapping[str, Contradiction]:
        return self.statements.get(quiz_id, {})
