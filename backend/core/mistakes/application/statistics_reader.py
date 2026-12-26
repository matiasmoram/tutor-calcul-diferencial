from core.mistakes.domain.repository import MistakeSessionRepository
from core.mistakes.domain.services.statistics import MistakeStatistics, mistake_statistics
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Period


class MistakeStatisticsReader:
    """How the sessions of a professor's scope went, taken together."""

    def __init__(self, sessions: MistakeSessionRepository) -> None:
        self._sessions = sessions

    async def read(self, scope: ReviewScope, period: Period) -> MistakeStatistics:
        return mistake_statistics(await self._sessions.practice(scope, period))
