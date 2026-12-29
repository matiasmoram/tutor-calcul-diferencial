from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.mistakes.domain.entities.parted_mistake_exercise import MistakePart
from core.shared.domain.ids import TheoryItemId

_SLIPS = ("calcul", "desigualtat")  # kinds of mistake that no result of the notes explains
_FOCUSED = 2  # a step that rests on more things does not say what to look at


def step_theory(course: Course, exercise: Exercise, part: MistakePart) -> list[TheoryItemId]:
    """What the sheet says that a flawed step rests on, for the student who has seen its correction. Not that the mistake
    breaks it: the sheet does not say so. Neither the examples nor what solves the exercise, whose other steps are still
    to come."""
    if part.mistake is None or part.mistake.kind in _SLIPS or part.step not in exercise.step_ids:
        return []
    items = dict.fromkeys(r.item_id for r in exercise.step(part.step).theory)
    reserved = course.reserved_ids(exercise)
    shown = [i for i in items if course.theory[i].kind not in ("exemple", "text") and i not in reserved]
    return shown if len(shown) <= _FOCUSED else []
