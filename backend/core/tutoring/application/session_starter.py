from core.course.domain.entities.course import Course
from core.shared.domain.clock import Clock
from core.shared.domain.ids import ExerciseId
from core.shared.domain.ownership import SessionOwner
from core.tutoring.application.opened_session import OpenedSession
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.repository import TutorSessionRepository


class SessionStarter:
    def __init__(self, course: Course, sessions: TutorSessionRepository, clock: Clock) -> None:
        self._course = course
        self._sessions = sessions
        self._clock = clock

    async def start(self, exercise_id: ExerciseId, owner: SessionOwner | None = None) -> OpenedSession:
        ex = self._course.exercise(exercise_id)
        session = TutorSession.start(ex.id, self._clock.now(), owner)
        await self._sessions.add(session)
        return OpenedSession.of(self._course, session)
