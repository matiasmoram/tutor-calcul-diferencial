from typing import Self

from pydantic import BaseModel, ConfigDict

from core.mistakes.domain.entities.mistake_grading import MistakeGrading
from core.mistakes.domain.values.mistake_kind import SourceKind
from core.shared.domain.ids import ParticipantId


class PlantedMistake(BaseModel):
    """A mistake of a document, and whether the student found it."""

    model_config = ConfigDict(frozen=True)

    kind: str
    found: bool


class GradedMarks(BaseModel):
    """How one submission went, of the whole document or of one part."""

    model_config = ConfigDict(frozen=True)

    score: int
    false_positives: int
    mistakes: list[PlantedMistake]

    @classmethod
    def of(cls, grading: MistakeGrading) -> Self:
        found = {a.mistake_id for a in grading.annotations}
        return cls(
            score=grading.score,
            false_positives=grading.false_positives,
            mistakes=[PlantedMistake(kind=m.kind, found=m.id in found) for m in grading.mistakes],
        )


class MistakePractice(BaseModel):
    """What the statistics need of a session: how its submissions went, without what the student wrote."""

    source_kind: SourceKind
    source_id: str
    participant_id: ParticipantId | None
    opened_at: float
    submissions: list[GradedMarks]
