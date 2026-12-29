from typing import Literal, get_args

from pydantic import BaseModel, Field, field_validator

from core.reports.domain.values.report_id import ReportId
from core.shared.domain.ownership import SessionOwner
from core.shared.domain.text import UNSTORABLE

# Contract values (HTTP, stored rows): Catalan.
ReportMode = Literal["tutor", "errades", "afirmacions", "contraexemples", "ordena", "altre"]
ReporterRole = Literal["alumne", "professor", "operador", "anonim"]
ReportStatus = Literal["obert", "resolt"]
REPORT_MODES: tuple[ReportMode, ...] = get_args(ReportMode)
REPORT_STATUSES: tuple[ReportStatus, ...] = get_args(ReportStatus)

MAX_SHOWN = 6000
MAX_COMMENT = 2000


class Report(BaseModel):
    """Someone flags something the models produced as wrong, with why: a mini ticket for whoever runs the tool.

    `shown` is what the page showed when it was flagged (the student's copy, as they saw it); `session_id` and `where`
    lead to what the tool kept of it (the turn's trace, the model calls of the session)."""

    id: ReportId
    created_at: float
    reporter: SessionOwner | None  # None: someone who did not enter from the learning platform
    role: ReporterRole
    mode: ReportMode
    session_id: str | None = Field(default=None, max_length=64)
    where: str = Field(default="", max_length=120)  # "torn 3", "part 2", "a4"...
    shown: str = Field(default="", max_length=MAX_SHOWN)
    comment: str = Field(min_length=1, max_length=MAX_COMMENT)
    page: str = Field(default="", max_length=300)
    status: ReportStatus = "obert"
    note: str = Field(default="", max_length=MAX_COMMENT)  # what whoever resolved it found or did
    resolved_at: float | None = None

    @field_validator("session_id", "where", "shown", "comment", "page", "note")
    @classmethod
    def _storable(cls, value: str | None) -> str | None:
        if value is not None and UNSTORABLE.search(value):
            raise ValueError("control characters")
        return value

    @field_validator("comment")
    @classmethod
    def _says_something(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("empty comment")
        return value.strip()

    def resolve(self, status: ReportStatus, note: str, now: float) -> "Report":
        return self.model_validate(
            self.model_dump()
            | {"status": status, "note": note.strip(), "resolved_at": now if status == "resolt" else None}
        )
