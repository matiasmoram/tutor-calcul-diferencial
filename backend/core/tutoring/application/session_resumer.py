from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.course.domain.entities.theory_item import TheoryItem
from core.course.domain.services.citations import cited_items
from core.shared.domain.clock import Clock
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.tutoring.application.opened_session import OpenedSession
from core.tutoring.application.turn_handler import TURN_CLAIM_TIMEOUT_S
from core.tutoring.domain.entities.tutor_turn import TutorTurn
from core.tutoring.domain.exceptions import TutorSessionNotFoundException
from core.tutoring.domain.repository import TutorSessionRepository


class ResumedTurn(BaseModel):
    turn: TutorTurn
    references: list[TheoryItem]


class ResumedSession(BaseModel):
    opened: OpenedSession
    turns: list[ResumedTurn]
    answering: bool  # a message of the student is being answered: its turn will appear when it ends


class SessionResumer:
    """The conversation so far, for the student who had it: a page reload must not lose their work."""

    def __init__(self, course: Course, sessions: TutorSessionRepository, clock: Clock) -> None:
        self._course = course
        self._sessions = sessions
        self._clock = clock

    async def resume(self, session_id: SessionId, requester: SessionOwner | None = None) -> ResumedSession:
        # Asked before the turns are read: one that ends meanwhile is at worst announced and already there, never lost.
        answering = await self._sessions.is_answering(session_id, self._clock.now() - TURN_CLAIM_TIMEOUT_S)
        session = await self._sessions.get(session_id)
        if not session.belongs_to(requester):
            raise TutorSessionNotFoundException(session_id)
        opened = OpenedSession.of(self._course, session)
        turns = [
            ResumedTurn(turn=turn, references=self._references(turn, opened.exercise.topic))
            for turn in await self._sessions.turns(session_id)
        ]
        return ResumedSession(opened=opened, turns=turns, answering=answering)

    def _references(self, turn: TutorTurn, topic: int | None) -> list[TheoryItem]:
        # The turn keeps the theory it was allowed to cite; an item since removed from the notes is left out.
        allowed = [self._course.theory[i] for i in turn.trace.allowed_theory if i in self._course.theory]
        return [self._course.theory[i] for i in cited_items(turn.tutor_text, allowed, topic)]
