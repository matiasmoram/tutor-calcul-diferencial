from core.course.domain.entities.course import Course
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Period
from core.tutoring.domain.repository import TutorSessionRepository
from core.tutoring.domain.services.statistics import TutorStatistics, tutor_statistics


class TutorStatisticsReader:
    """How the sessions of a professor's scope went with the tutor, taken together."""

    def __init__(self, course: Course, sessions: TutorSessionRepository) -> None:
        self._course = course
        self._sessions = sessions

    async def read(self, scope: ReviewScope, period: Period) -> TutorStatistics:
        return tutor_statistics(await self._sessions.practice(scope, period), self._course)
