from core.reports.domain.entities.report import Report, ReportStatus
from core.reports.domain.exceptions import ReportNotFoundException
from core.reports.domain.repository import ReportRepository
from core.reports.domain.values.report_id import ReportId
from core.shared.domain.clock import Clock
from core.shared.domain.ownership import ReviewScope

MAX_LISTED = 500


class ReportBrowser:
    """The flags a professor may see (their activity's, or every one for whoever runs the tool), and their status."""

    def __init__(self, reports: ReportRepository, clock: Clock) -> None:
        self._reports = reports
        self._clock = clock

    async def list_reports(self, scope: ReviewScope, status: ReportStatus | None = None) -> list[Report]:
        return await self._reports.of_scope(scope, status, MAX_LISTED)

    async def set_status(self, report_id: ReportId, scope: ReviewScope, status: ReportStatus, note: str) -> Report:
        report = await self._reports.get(report_id)
        if not scope.covers(report.reporter):
            raise ReportNotFoundException(report_id)
        updated = report.resolve(status, note, self._clock.now())
        await self._reports.save(updated)
        return updated
