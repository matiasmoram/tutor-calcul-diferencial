from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.entities.problem_sheet import ProblemSheet
from core.course.domain.entities.theory_item import TheoryItem
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.services.theory_access import SheetTheoryUse, background_theory, sheet_theory


class OpenedSession(BaseModel):
    """A session as its student finds it, new or resumed."""

    session: TutorSession
    exercise: Exercise
    sheet: ProblemSheet
    # Background theory the student may read from the start (never the items that solve the exercise).
    background_theory: list[TheoryItem]
    # Professor panel only: every item the sheet cites, with where it is used.
    sheet_theory: list[SheetTheoryUse]

    @classmethod
    def of(cls, course: Course, session: TutorSession) -> "OpenedSession":
        ex = course.exercise(session.exercise_id)
        return cls(
            session=session,
            exercise=ex,
            sheet=course.sheet(ex.sheet_id),
            background_theory=background_theory(course, ex),
            sheet_theory=sheet_theory(course, ex),
        )
