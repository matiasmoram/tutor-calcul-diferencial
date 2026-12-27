from pydantic import BaseModel

from core.shared.domain.ids import TheoryItemId


class PracticeNotion(BaseModel):
    """A part of the course coarse enough for several steps to say something about how a student does in it."""

    id: str
    name: str
    items: list[TheoryItemId]
