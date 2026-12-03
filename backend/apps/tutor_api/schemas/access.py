from typing import Literal

from pydantic import BaseModel

from core.access.application.access_resolver import EnteredActivity


class AccessResponse(BaseModel):
    """Who the viewer is in the activity they entered from."""

    rol: Literal["alumne", "professor"]
    activitat: str

    @classmethod
    def from_entity(cls, entered: EnteredActivity) -> "AccessResponse":
        return cls(
            rol="professor" if entered.access.role == "professor" else "alumne", activitat=entered.activity.title
        )
