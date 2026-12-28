from typing import Literal

from pydantic import BaseModel

from core.shared.domain.ids import TheoryItemId

# Contract values: the pages of the web, by their address (Catalan).
Activity = Literal["errades", "afirmacions", "ordena", "contraexemples", "exercicis"]
Reason = Literal[
    "ha_fallat",  # the student has just failed on what `item` says
    "es_recolza",  # the step where they missed the mistake rests on `item`
    "mateix_resultat",  # it is about the result they have just worked on
    "altra_part",  # another proof of that same result
    "mateix_exercici",  # the exercise they have just closed, solved with mistakes
    "fes_lo",  # the exercise whose solution they have just read
    "seguent",  # the next one of its list
    "tema",  # the exercises of the topic
    "fi_del_tema",  # a quiz on the topic whose last exercise they have closed
]


class NextStep(BaseModel):
    """Somewhere to go after finishing something, and why. The web writes it in words."""

    activity: Activity
    id: str  # of the exercise, the sheet, the result, the proof or the challenge it opens
    reason: Reason
    item: TheoryItemId | None = None  # the result it is about
    title: str = ""  # of a proof or a challenge
