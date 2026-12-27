from typing import Literal

from pydantic import BaseModel

Outcome = Literal[
    "completa",  # every line of the proof, in an order that holds
    "incompleta",  # what there is holds, and lines are missing
    "salt",  # a line uses something that is not there yet
    "falsa",  # a line that is false or not justified
    "parts",  # a part starts before the previous one ends
]


class Mark(BaseModel):
    """What is right in an order: the lines before `position`, or all of them if no line fails."""

    outcome: Outcome
    position: int | None = None  # of the first line that fails, from 0
    feedback: str = ""
