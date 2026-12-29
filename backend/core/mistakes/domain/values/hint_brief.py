from collections.abc import Sequence

from pydantic import BaseModel

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake
from core.mistakes.domain.entities.parted_mistake_exercise import PartView
from core.mistakes.domain.values.asked_hint import MAX_HINTS, AskedHint
from core.mistakes.domain.values.hint_situation import HintSituation
from core.mistakes.domain.values.located_annotation import LocatedAnnotation


class HintBrief(BaseModel):
    """All that a hint is written from, and checked against."""

    view: PartView  # the text the student reads
    mistake: DeclaredMistake
    situation: HintSituation
    marks: list[LocatedAnnotation]
    message: str
    earlier: list[AskedHint]  # of this part, oldest first
    stored_is_safe: bool = False  # the stored hint, by the same checks: not every document's keeps the answer

    @property
    def number(self) -> int:
        return len(self.earlier) + 1

    @property
    def is_stuck(self) -> bool:
        """The marks are where they were at the last hint, or this is the last one there is. A new reason for a mark on
        the error is worth a hint of its own."""
        if not self.earlier:
            return False
        last = self.earlier[-1].marks
        reasoned_again = self.situation is HintSituation.ON_THE_MISTAKE_EXPLAINED and _reasons(last) != _reasons(
            self.marks
        )
        return self.number == MAX_HINTS or (_places(last) == _places(self.marks) and not reasoned_again)

    @property
    def student_words(self) -> list[str]:
        """Everything the student has written about the part, now and with the earlier hints."""
        before = [text for hint in self.earlier for text in (hint.message, *(m.comment for m in hint.marks))]
        return [text for text in (*before, *(m.comment for m in self.marks), self.message) if text]


def _places(marks: Sequence[Annotation | LocatedAnnotation]) -> set[tuple[int, int, int]]:
    return {(m.fragment, m.start, m.end) for m in marks}


def _reasons(marks: Sequence[Annotation | LocatedAnnotation]) -> set[str]:
    return {m.comment.strip() for m in marks}


class HintDraft(BaseModel):
    text: str
    giveaways: list[str] = []  # what would tell the student where the error is or why, as its writer listed it first


class RejectedHint(BaseModel):
    text: str
    problems: list[str]
