from pydantic import BaseModel

from core.mistakes.domain.entities.annotation import Annotation

# The first one orients, the second makes it concrete and the third is all that can be said without giving the answer.
MAX_HINTS = 3


class AskedHint(BaseModel):
    """A hint a student got in one part, with the work they had when they asked for it."""

    part: int
    marks: list[Annotation]  # not submitted yet
    message: str
    text: str
    live: bool  # written for that work; otherwise it is the document's stored hint
    at: float
