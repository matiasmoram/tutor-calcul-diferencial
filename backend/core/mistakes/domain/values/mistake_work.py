from pydantic import BaseModel

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_grading import MistakeGrading
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.values.asked_hint import AskedHint


class MistakeSubmission(BaseModel):
    """What the student handed in, of the whole document or of one part, and how it was graded."""

    part: int | None
    annotations: list[Annotation]
    hint_used: bool
    grading: MistakeGrading
    at: float


class MistakeWork(BaseModel):
    """Everything kept of one session: the session and its submissions, in order."""

    session: MistakeSession
    submissions: list[MistakeSubmission]


class HintedMistakeWork(MistakeWork):
    hints: list[AskedHint]  # oldest first
