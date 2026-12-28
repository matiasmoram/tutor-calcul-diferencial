import re
import time

import pytest

from core.counterexamples.application.submission_grader import SubmissionGrader, SubmissionGraderInput
from core.counterexamples.domain.exceptions import InvalidSubmissionException, UnknownSpecException
from core.counterexamples.domain.values.spec_id import SpecId
from core.counterexamples.domain.values.submission import Submission, property_checks
from core.counterexamples.domain.values.verdict import SubmissionResult
from core.counterexamples.infra.pool_property_checker import PoolPropertyChecker, VerdictCache
from core.shared.math.infra.sympy_pool import SympyCheckPool
from tests.fixtures.counterexamples import authored_challenges


@pytest.fixture
def grader() -> SubmissionGrader:
    return SubmissionGrader(authored_challenges(), PoolPropertyChecker(SympyCheckPool(in_process=True), VerdictCache()))


def submission(function: str, value: str = "0", **certificates: object) -> Submission:
    return Submission.model_validate({"funcio": function, "valor": value, "certificats": certificates})


async def grade(grader: SubmissionGrader, spec_id: str, body: Submission, reveal: bool = False) -> SubmissionResult:
    return await grader.grade(SubmissionGraderInput(spec_id=SpecId(spec_id), submission=body, reveal_example=reveal))


async def test_a_counterexample_with_its_certificates_passes(grader: SubmissionGrader) -> None:
    body = submission("x*y/(x**2+y**2)", discontinua={"camins": [{"x": "t", "y": "t"}]})
    result = await grade(grader, "parcials-sense-continuitat", body)
    assert [v.status for v in result.verdicts] == ["ok", "ok"] and result.passed and result.rigorous
    assert result.example is not None and result.example.explanation


async def test_a_function_without_the_property_fails_and_says_why(grader: SubmissionGrader) -> None:
    body = submission("x**2+y**2", discontinua={"camins": [{"x": "t", "y": "t"}]})
    result = await grade(grader, "parcials-sense-continuitat", body)
    assert not result.passed and result.verdicts[1].status == "indeterminat" and result.verdicts[1].detail
    assert result.example is None
    assert (await grade(grader, "parcials-sense-continuitat", body, reveal=True)).example is not None


async def test_a_bound_makes_it_plausible_not_rigorous(grader: SubmissionGrader) -> None:
    body = submission("x**2*y/(x**2+y**2)", continua={"fita": "r"})
    result = await grade(grader, "direccionals-no-diferenciable", body)
    assert result.passed and not result.rigorous


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (submission("x*y*z"), "només de x, y"),
        (submission("x**"), "La funció"),
        (submission("x*y", discontinua={"camins": [{"x": "s", "y": "t"}]}), "Camí 1"),
        (submission("x", value="x"), "valor a l'origen"),
        (submission("limit(x, x, 0)"), "no es pot fer servir limit"),
        # Read without evaluating: a power tower must not freeze the event loop before reaching a worker.
        (submission("9**9**9**9*z"), "potència massa gran"),
    ],
)
async def test_unreadable_input_is_rejected_before_any_check(
    grader: SubmissionGrader, body: Submission, message: str
) -> None:
    with pytest.raises(InvalidSubmissionException, match=message) as e:
        await grade(grader, "parcials-sense-continuitat", body)
    assert e.value.error_code == 422


@pytest.mark.parametrize(
    "function",
    [
        "sin((9**999)**999)*x",
        "sin(((9**999)**999)**999)*x",
        "x*exp(exp(999))",
        "x*floor(sin((9**999)**999))",
        "x*Max(1,sin((9**999)**999))",
        "x*9**999",
        "floor(exp(999))*x",
    ],
)
async def test_a_number_is_measured_before_it_is_computed(grader: SubmissionGrader, function: str) -> None:
    start = time.monotonic()
    with pytest.raises(InvalidSubmissionException, match="massa gran"):
        await grade(grader, "parcials-sense-continuitat", submission(function))
    assert time.monotonic() - start < 1


@pytest.mark.parametrize("function", ["x,y", "1,5*x", "sin", "cbrt", "()", "Max", "x/0", "x+log(0)"])
async def test_what_is_not_a_formula_is_refused_not_a_crash(grader: SubmissionGrader, function: str) -> None:
    with pytest.raises(InvalidSubmissionException, match="La funció") as e:
        await grade(grader, "parcials-sense-continuitat", submission(function))
    assert e.value.field == "funcio"


@pytest.mark.parametrize(
    ("spec_id", "certificates", "field"),
    [
        (
            "parcials-sense-continuitat",
            {"discontinua": {"camins": [{"x": "t", "y": "t"}, {"x": "t", "y": "t^2000"}]}},
            "discontinua.1.y",
        ),
        ("continua-sense-parcial", {"continua": {"fita": "r/10000000"}}, "continua.fita"),
        (
            "parcials-sense-direccional",
            {"alguna_direccional_no_existeix": {"direccio": {"u": "1", "w": "x"}}},
            "alguna_direccional_no_existeix.w",
        ),
    ],
)
async def test_a_refusal_names_the_field(
    grader: SubmissionGrader, spec_id: str, certificates: dict[str, object], field: str
) -> None:
    with pytest.raises(InvalidSubmissionException) as e:
        await grade(grader, spec_id, submission("x*y", **certificates))
    assert e.value.field == field


async def test_a_path_keeps_its_number_when_the_first_one_is_blank(grader: SubmissionGrader) -> None:
    def second(x: str) -> Submission:
        return submission("x*y", discontinua={"camins": [{"x": "", "y": ""}, {"x": x, "y": "t"}]})

    with pytest.raises(InvalidSubmissionException, match="Camí 2") as e:
        await grade(grader, "parcials-sense-continuitat", second("t^2000"))
    assert e.value.field == "discontinua.1.x"
    result = await grade(grader, "parcials-sense-continuitat", second("sqrt(-t)"))
    assert any("El camí 2 no és al pla" in v.detail for v in result.verdicts)


def test_only_the_paths_of_the_properties_asked_reach_the_checker() -> None:
    diagonal, unread = {"camins": [{"x": "t", "y": "t"}]}, {"camins": [{"x": "limit(t,t,0)+10**10**9", "y": "t"}]}
    [check] = property_checks(submission("x*y", discontinua=diagonal, no_diferenciable=unread), ["discontinua"])
    assert [p.x for p in check.context_paths] == ["t"]


async def test_unknown_challenge(grader: SubmissionGrader) -> None:
    with pytest.raises(UnknownSpecException):
        await grade(grader, "nope", submission("x"))


@pytest.mark.parametrize(
    ("function", "message"),
    [("2x*y", "2*x"), ("|x|", "Abs(...)"), ("xy/(x**2+y**2)", "vols dir x*y?")],
)
async def test_common_typing_mistakes_get_the_fix(grader: SubmissionGrader, function: str, message: str) -> None:
    with pytest.raises(InvalidSubmissionException, match=re.escape(message)):
        await grade(grader, "parcials-sense-continuitat", submission(function))


async def test_an_exponential_tower_is_rejected_before_any_worker(grader: SubmissionGrader) -> None:
    with pytest.raises(InvalidSubmissionException, match="exponencials niades"):
        await grade(grader, "parcials-sense-continuitat", submission("exp(-exp(exp(1/(x**2+y**2))))"))


@pytest.mark.parametrize("value", ["10**10**9", "2**5000"])
async def test_huge_powers_are_rejected_before_any_worker(grader: SubmissionGrader, value: str) -> None:
    with pytest.raises(InvalidSubmissionException, match="potència massa gran"):
        await grade(grader, "parcials-sense-continuitat", submission("x*y", value=value))


@pytest.mark.parametrize("function", ["x*y*exp(-10**32*(x**2+y**2))", "x*y/10**7", "x*y*exp(-x**2/10**(-7))"])
async def test_extreme_constants_are_rejected_before_any_worker(grader: SubmissionGrader, function: str) -> None:
    with pytest.raises(InvalidSubmissionException, match="massa gran o massa petit"):
        await grade(grader, "parcials-sense-continuitat", submission(function))
