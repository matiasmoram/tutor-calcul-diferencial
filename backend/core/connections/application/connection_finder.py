from collections.abc import Sequence

from core.connections.domain.entities.material import Material, Piece, ShownSolutions
from core.connections.domain.ports import ReadyPool
from core.connections.domain.services.connections import Connections
from core.course.domain.entities.course import Course
from core.course.domain.services.course_map import CourseMap


class ConnectionFinder:
    """The connections with what is ready at this moment: documents and quizzes are generated while the app runs."""

    def __init__(
        self,
        course: Course,
        course_map: CourseMap,
        proofs: Sequence[Piece],
        challenges: Sequence[Piece],
        shown: ShownSolutions,
        pool: ReadyPool,
    ) -> None:
        self._course = course
        self._map = course_map
        self._proofs = proofs
        self._challenges = challenges
        self._shown = shown
        self._pool = pool

    async def now(self) -> Connections:
        material = Material(
            documents=await self._pool.documents(),
            quizzes=await self._pool.quizzes(),
            proofs=self._proofs,
            challenges=self._challenges,
            shown=self._shown,
        )
        return Connections(self._course, self._map, material)
