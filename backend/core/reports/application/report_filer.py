from pydantic import BaseModel

from core.access.domain.values.viewer import Viewer
from core.reports.domain.entities.report import Report, ReporterRole, ReportMode
from core.reports.domain.repository import ReportRepository
from core.reports.domain.values.report_id import ReportId
from core.shared.domain.clock import Clock
from core.shared.domain.ownership import SessionOwner


class ReportFilerInput(BaseModel):
    mode: ReportMode
    session_id: str | None = None
    where: str = ""
    shown: str = ""
    comment: str
    page: str = ""


class ReportFiler:
    """Stores a flag as it is sent: what the page showed and why its reader thinks it is wrong."""

    def __init__(self, reports: ReportRepository, clock: Clock) -> None:
        self._reports = reports
        self._clock = clock

    async def file(self, request: ReportFilerInput, viewer: Viewer, reporter: SessionOwner | None) -> Report:
        report = Report.model_validate(
            request.model_dump()
            | {
                "id": ReportId.generate(),
                "created_at": self._clock.now(),
                "reporter": reporter,
                "role": reporter_role(viewer),
            }
        )
        await self._reports.add(report)
        return report


def reporter_role(viewer: Viewer) -> ReporterRole:
    """Who flagged it, as a professor reading the flags needs to know: whoever runs the tool, a professor or a student
    of the activity, or someone who did not enter from the learning platform."""
    if viewer.operator:
        return "operador"
    if viewer.access is None:
        return "anonim"
    return "professor" if viewer.access.is_professor else "alumne"
