from core.reports.domain.entities.report import Report, ReportStatus
from core.reports.domain.repository import ReportRepository
from core.shared.domain.ownership import ReviewScope

MAX_LISTED = 500


class ReportBrowser:
    """The flags a professor may see: their activity's, or every one for whoever runs the tool."""

    def __init__(self, reports: ReportRepository) -> None:
        self._reports = reports

    async def list_reports(self, scope: ReviewScope, status: ReportStatus | None = None) -> list[Report]:
        return await self._reports.of_scope(scope, status, MAX_LISTED)
