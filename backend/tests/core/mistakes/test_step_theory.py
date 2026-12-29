from core.course.domain.values.theory_ref import TheoryRef
from core.mistakes.domain.services.step_theory import step_theory
from tests.core.mistakes.builders import COURSE, parted

DOCUMENT = parted()  # t2-4c: part 1 is right, parts 2 and 3 have a mistake
EXERCISE = COURSE.exercise("t2-4c")
PART = DOCUMENT.part(3)


def _theory(*refs: str, kind: str = "logica", reserved: tuple[str, ...] = ()) -> list[str]:
    """What is shown if the step of the part rested on `refs`."""
    assert PART.mistake is not None
    steps = [
        s.model_copy(update={"theory": [TheoryRef(r) for r in refs]}) if s.id == PART.step else s
        for s in EXERCISE.steps
    ]
    exercise = EXERCISE.model_copy(update={"steps": steps, "reserved_theory": [TheoryRef(r) for r in reserved]})
    part = PART.model_copy(update={"mistake": PART.mistake.model_copy(update={"kind": kind})})
    return [*step_theory(COURSE, exercise, part)]


def test_a_flawed_step_shows_what_its_sheet_says_it_rests_on() -> None:
    assert _theory("T2.10", "T2.6") == ["T2.10", "T2.6"]


def test_nothing_when_it_would_not_help_or_there_is_no_mistake() -> None:
    assert _theory("T2.10", kind="calcul") == _theory("T2.10", kind="desigualtat") == []
    assert _theory("T2.10", "T2.6", "T2.14") == []  # too many to say what to look at
    assert _theory("T2.13", "T2.10") == ["T2.10"]  # not an example
    assert step_theory(COURSE, EXERCISE, DOCUMENT.part(1)) == []


def test_never_what_solves_the_exercise() -> None:
    assert _theory("T2.10", "T2.12", reserved=("T2.12",)) == ["T2.10"]
