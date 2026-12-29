from core.mistakes.domain.repository import AskedHintRepository, MistakeSessionRepository
from core.mistakes.domain.values.mistake_work import HintedMistakeWork
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Cursor, Page, PageRequest


class MistakeSessionExporter:
    """The sessions of a professor's scope with what each student marked and wrote and the hints they got, for analysis
    elsewhere."""

    def __init__(self, sessions: MistakeSessionRepository, hints: AskedHintRepository) -> None:
        self._sessions = sessions
        self._hints = hints

    async def page(self, scope: ReviewScope, request: PageRequest) -> Page[HintedMistakeWork]:
        works = await self._sessions.work(scope, request)
        hints = await self._hints.of_sessions([w.session.id for w in works])
        found = [
            HintedMistakeWork(session=w.session, submissions=w.submissions, hints=hints[w.session.id]) for w in works
        ]
        return Page.of(found, request.limit, lambda w: Cursor(at=w.session.created_at, id=w.session.id))
