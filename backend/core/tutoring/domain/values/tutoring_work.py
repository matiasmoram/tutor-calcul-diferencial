from pydantic import BaseModel

from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.entities.tutor_turn import TutorTurn


class TutoringWork(BaseModel):
    """Everything kept of one tutor session: the session and its turns, in order."""

    session: TutorSession
    turns: list[TutorTurn]
    unreadable_turns: int = 0  # stored by an older version in a shape this one cannot read, left out
