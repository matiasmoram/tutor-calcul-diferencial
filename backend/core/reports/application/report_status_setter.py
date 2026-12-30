from core.reports.domain.entities.report import Report, ReportStatus
from core.reports.domain.exceptions import ReportNotFoundException
from core.reports.domain.repository import ReportRepository
from core.reports.domain.values.report_id import ReportId
from core.shared.domain.clock import Clock
from core.shared.domain.ownership import ReviewScope


class ReportStatusSetter:
    """Resolves or reopens a flag the professor may see; one they may not is as unknown as one that does not exist."""

    def __init__(self, reports: ReportRepository, clock: Clock) -> None:
        self._reports = reports
        self._clock = clock

    async def set_status(self, report_id: ReportId, scope: ReviewScope, status: ReportStatus, note: str) -> Report:
        report = await self._reports.get(report_id)
        if not scope.covers(report.reporter):
            raise ReportNotFoundException(report_id)
        updated = report.resolve(status, note, self._clock.now())
        await self._reports.save(updated)
        return updated
