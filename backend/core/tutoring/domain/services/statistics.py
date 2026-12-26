"""Where a group gets stuck with the tutor, counted over its sessions."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from statistics import fmean

from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.shared.domain.attendance import Visit, students_in
from core.shared.domain.ids import ExerciseId
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.tutor_practice import TutorPractice

# From this hint level the tutor starts to tell the detail of the step.
HARD_STEP_LEVEL = 3


class HardStep(BaseModel):
    """The step of an exercise that needed a detailed hint, or was shown, in the most sessions."""

    step_id: str
    sessions: int


class ExerciseStatistics(BaseModel):
    exercise_id: ExerciseId
    sessions: int
    students: int
    solved: int
    helped: int  # sessions in which the tutor had to show a whole step
    messages: float  # the student's, on average
    hard_step: HardStep | None


class MisconceptionStatistics(BaseModel):
    misconception_id: str
    sessions: int
    exercises: int


class TutorStatistics(BaseModel):
    visits: list[Visit]
    solved: int
    helped: int
    exercises: list[ExerciseStatistics]  # the most practised first
    misconceptions: list[MisconceptionStatistics]  # the most common first


def tutor_statistics(practices: Sequence[TutorPractice], course: Course) -> TutorStatistics:
    """Sessions left without a word do not count."""
    practised = [p for p in practices if p.state.turns]
    by_exercise: defaultdict[ExerciseId, list[TutorPractice]] = defaultdict(list)
    for p in practised:
        by_exercise[p.exercise_id].append(p)
    exercises = [_exercise(exercise_id, sessions) for exercise_id, sessions in by_exercise.items()]
    return TutorStatistics(
        visits=[_visit(p) for p in practised],
        solved=sum(p.state.closed for p in practised),
        helped=sum(bool(p.state.shown) for p in practised),
        exercises=sorted(exercises, key=lambda e: (-e.sessions, e.exercise_id)),
        misconceptions=_misconceptions(practised, course),
    )


def _visit(practice: TutorPractice) -> Visit:
    return Visit(at=practice.opened_at, participant_id=practice.participant_id)


def _exercise(exercise_id: ExerciseId, sessions: list[TutorPractice]) -> ExerciseStatistics:
    hard = Counter(step for p in sessions for step in _hard_steps(p.state))
    top = min(hard, key=lambda step: (-hard[step], step), default=None)
    return ExerciseStatistics(
        exercise_id=exercise_id,
        sessions=len(sessions),
        students=students_in([_visit(p) for p in sessions]),
        solved=sum(p.state.closed for p in sessions),
        helped=sum(bool(p.state.shown) for p in sessions),
        messages=fmean(p.state.turns for p in sessions),
        hard_step=HardStep(step_id=top, sessions=hard[top]) if top else None,
    )


def _hard_steps(state: SessionState) -> set[str]:
    return {step for step, level in state.level_per_step.items() if level >= HARD_STEP_LEVEL} | set(state.shown)


def _misconceptions(practised: list[TutorPractice], course: Course) -> list[MisconceptionStatistics]:
    sessions: Counter[str] = Counter()
    exercises: defaultdict[str, set[ExerciseId]] = defaultdict(set)
    for p in practised:
        sheet = course.exercises.get(p.exercise_id)  # None: an exercise the collection no longer has
        for found in sheet.misconceptions_of(list(p.state.mistakes_seen)) if sheet else []:
            sessions[found] += 1
            exercises[found].add(p.exercise_id)
    return [
        MisconceptionStatistics(misconception_id=m, sessions=sessions[m], exercises=len(exercises[m]))
        for m in sorted(sessions, key=lambda m: (-sessions[m], m))
    ]
