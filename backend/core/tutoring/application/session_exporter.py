from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Cursor, Page, PageRequest
from core.tutoring.domain.repository import TutorSessionRepository
from core.tutoring.domain.values.tutoring_work import TutoringWork


class SessionExporter:
    """The tutor sessions of a professor's scope with every turn, for analysis elsewhere."""

    def __init__(self, sessions: TutorSessionRepository) -> None:
        self._sessions = sessions

    async def page(self, scope: ReviewScope, request: PageRequest) -> Page[TutoringWork]:
        found = await self._sessions.work(scope, request)
        return Page.of(found, request.limit, lambda w: Cursor(at=w.session.created_at, id=w.session.id))
