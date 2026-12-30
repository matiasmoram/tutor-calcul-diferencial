from pydantic import BaseModel

from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake
from core.mistakes.domain.values.llm_outputs import PartReport


class ReviewedPart(BaseModel):
    """A part of a "per_parts" document written outside the app, with an error that passed stage B's code gates, and
    the independent review of it as flawed (`report`, None when there is none)."""

    part: int
    fragments: list[str]  # the part as flawed
    mistake: DeclaredMistake
    report: PartReport | None
    reviewed_in: str  # where its review was looked for: named when there is none
