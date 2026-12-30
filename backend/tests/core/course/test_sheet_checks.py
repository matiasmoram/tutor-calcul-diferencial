"""The rules of a solution sheet (domain/services/sheet_checks), on authored sheets broken one rule at a time."""

from core.course.domain.services.sheet_checks import (
    authoring_problems,
    check_failures,
    declared_checks,
    sheet_problems,
)
from core.shared.math.sympy_checks import CheckResult, CheckStatus
from tests.fixtures.course import authored_course

COURSE = authored_course()
PATTERN = r"\bclau\b"


def test_every_authored_sheet_keeps_the_rules() -> None:
    assert not {ex.id: p for ex in COURSE.exercises.values() if (p := authoring_problems(ex, COURSE))}


def test_a_sheet_needs_two_steps_and_two_common_mistakes_each_with_its_misconception() -> None:
    ex = COURSE.exercise("t2-4c")
    mistake = ex.common_mistakes[0].model_copy(update={"misconception": None})
    broken = ex.model_copy(update={"steps": ex.steps[:1], "common_mistakes": [mistake]})
    problems = sheet_problems(broken, COURSE)
    assert "needs at least 2 steps" in problems and "needs at least 2 common errors" in problems
    assert f"error {mistake.id}: no concepcio (one of backend/concepcions.yaml)" in problems


def test_a_leak_regex_must_match_its_own_detail_and_no_hint() -> None:
    ex = COURSE.exercise("t2-4c")
    step = ex.steps[0]
    guarded = step.model_copy(update={"leak_patterns": [PATTERN], "idea": "la clau", "detail": "Sense res."})
    mistake = ex.common_mistakes[0].model_copy(update={"question": "On és la clau?"})
    broken = ex.model_copy(update={"steps": [guarded, *ex.steps[1:]], "common_mistakes": [mistake]})
    problems = sheet_problems(broken, COURSE)
    assert f"step {step.id}: no leak regex matches its own detall" in problems
    assert f"step {step.id}: idea matches banned regex {PATTERN!r}" in problems
    assert f"error {mistake.id}: Socratic question matches banned regex of step {step.id} ({PATTERN!r})" in problems


def test_the_id_dollars_preamble_and_theory_of_a_sheet() -> None:
    ex = COURSE.exercise("t2-4c")
    broken = ex.model_copy(update={"id": "t2-4", "statement": "$x", "preamble": "Abans: $x"})
    problems = sheet_problems(broken, COURSE)
    assert "id must be t2-4c, got 't2-4'" in problems
    assert "enunciat: unbalanced $" in problems
    assert "preambul repeats enunciat: the student reads the statement twice" in problems
    steps = [s.model_copy(update={"theory": []}) for s in ex.steps]
    without_theory = ex.model_copy(update={"theory": [], "reserved_theory": [], "steps": steps})
    assert "cites no theory at all (add the definitions/results it uses)" in authoring_problems(without_theory, COURSE)
    assert "cites no theory at all (add the definitions/results it uses)" not in sheet_problems(without_theory, COURSE)


def test_a_declared_computation_sympy_does_not_confirm_is_a_problem() -> None:
    exercises = [ex for ex in COURSE.exercises.values() if ex.checks][:2]
    checks = declared_checks(exercises)
    assert [c for _, c in checks] == [c for ex in exercises for c in ex.checks]
    statuses: list[CheckStatus] = ["falla", "indeterminat", *["ok"] * (len(checks) - 2)]
    results = [CheckResult(status=s, computed="1" if s == "falla" else "") for s in statuses]
    (ex_id, first), (other_id, second) = checks[:2]
    assert check_failures(checks, results) == [
        f"{ex_id}: check «{first.description or first.expression}»: falla, sympy gives 1",
        f"{other_id}: check «{second.description or second.expression}»: indeterminat",
    ]
