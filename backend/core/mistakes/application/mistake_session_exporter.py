from core.mistakes.domain.repository import MistakeSessionRepository
from core.mistakes.domain.values.mistake_work import MistakeWork
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Cursor, Page, PageRequest


class MistakeSessionExporter:
    """The sessions of a professor's scope with what each student marked and wrote, for analysis elsewhere."""

    def __init__(self, sessions: MistakeSessionRepository) -> None:
        self._sessions = sessions

    async def page(self, scope: ReviewScope, request: PageRequest) -> Page[MistakeWork]:
        found = await self._sessions.work(scope, request)
        return Page.of(found, request.limit, lambda w: Cursor(at=w.session.created_at, id=w.session.id))
