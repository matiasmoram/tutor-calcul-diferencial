from pydantic import BaseModel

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

    async def file(self, request: ReportFilerInput, reporter: SessionOwner | None, role: ReporterRole) -> Report:
        report = Report.model_validate(
            request.model_dump()
            | {"id": ReportId.generate(), "created_at": self._clock.now(), "reporter": reporter, "role": role}
        )
        await self._reports.add(report)
        return report
