from typing import Literal

from pydantic import BaseModel

from core.access.application.access_resolver import EnteredActivity
from core.access.application.export_key_issuer import IssuedExportKey


class AccessResponse(BaseModel):
    """Who the viewer is in the activity they entered from."""

    rol: Literal["alumne", "professor"]
    activitat: str

    @classmethod
    def from_entity(cls, entered: EnteredActivity) -> "AccessResponse":
        return cls(rol="professor" if entered.access.is_professor else "alumne", activitat=entered.activity.title)


class ExportKeyResponse(BaseModel):
    clau: str  # shown once
    caduca: float

    @classmethod
    def from_entity(cls, issued: IssuedExportKey) -> "ExportKeyResponse":
        return cls(clau=issued.token, caduca=issued.key.expires_at)
