from abc import ABC, abstractmethod

from core.reports.domain.entities.report import Report, ReportStatus
from core.reports.domain.values.report_id import ReportId
from core.shared.domain.ownership import ReviewScope


class ReportRepository(ABC):
    @abstractmethod
    async def add(self, report: Report) -> None: ...

    @abstractmethod
    async def get(self, report_id: ReportId) -> Report:
        """Raises ReportNotFoundException."""

    @abstractmethod
    async def save(self, report: Report) -> None: ...

    @abstractmethod
    async def of_scope(self, scope: ReviewScope, status: ReportStatus | None, limit: int) -> list[Report]:
        """The reports of the scope's reporters, newest first. An activity's scope never sees anonymous ones."""
