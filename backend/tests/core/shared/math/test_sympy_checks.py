import pytest

from core.shared.math.sympy_checks import InvalidExpression, MathCheck, Side, evaluate_one, parse
from tests.core.shared.math.builders import ITERATED, check


@pytest.mark.parametrize(
    ("c", "status"),
    [
        (ITERATED, "ok"),
        (check("limit", "x*(m*x)/(x**2+(m*x)**2)", "0"), "falla"),
        (check("no_limit", "sin(1/y)", variable="y"), "ok"),
        (check("no_limit", "y*sin(1/y)", variable="y"), "falla"),
        (check("no_limit", "Abs(x)/x"), "ok"),
        (check("igualtat", "diff(x**2*y, x)", "2*x*y", variable="", point=""), "ok"),
        (check("igualtat", "sqrt(x**2)", "x", variable="", point=""), "falla"),
        (check("limit", "x^2*(x^2)/(x^4+(x^2)^2)", "1/2"), "ok"),
    ],
)
def test_sympy_checks(c: MathCheck, status: str) -> None:
    assert evaluate_one(c).status == status


@pytest.mark.parametrize(
    "expr", ["__import__('os').system('x')", "x.__class__", "open(x)", "lambda: 1", "x; y", "eval(x)"]
)
def test_checks_never_eval_untrusted_python(expr: str) -> None:
    r = evaluate_one(check("limit", expr, "0"))
    assert r.status == "indeterminat" and r.detail


@pytest.mark.parametrize(
    ("c", "status"),
    [
        (check("limit", "1/x**2", "oo"), "ok"),
        (check("limit", "1/x**2", "0"), "falla"),
        (check("no_limit", "1/x**2"), "ok"),  # infinite: no limit in the reals
        (check("limit", "Abs(x)/x", "1"), "falla"),  # each side has its own
    ],
)
def test_infinite_and_missing_limits(c: MathCheck, status: str) -> None:
    assert evaluate_one(c).status == status


@pytest.mark.parametrize(("side", "limit"), [("dreta", "1"), ("esquerra", "-1")])
def test_a_limit_from_one_side(side: Side, limit: str) -> None:
    one_sided = check("limit", "Abs(x)/x", limit).model_copy(update={"side": side})
    assert evaluate_one(one_sided).status == "ok"
    assert evaluate_one(one_sided.model_copy(update={"value": "0"})).status == "falla"


def test_a_variable_outside_the_course_is_named() -> None:
    result = evaluate_one(check("limit", "x*z", "0", variable="t0"))
    assert result.status == "indeterminat" and "variable no vàlida «t0»" in result.detail


@pytest.mark.parametrize("text", ["x,y", "sin", "()", "Max"])
def test_what_is_not_an_expression_is_refused(text: str) -> None:
    with pytest.raises(InvalidExpression, match="no és una fórmula"):
        parse(text)


def test_a_line_break_is_a_space() -> None:
    assert parse("x+\ny") == parse("x+y")
    with pytest.raises(InvalidExpression):
        parse("x\ny")


def test_nothing_is_computed_in_an_unevaluated_formula() -> None:
    assert parse("floor(7/2)", evaluate=False).args and parse("Max(1,2)", evaluate=False).args


def test_unknown_kind_is_undecided_not_an_error() -> None:
    assert evaluate_one(check("derivada", "x")).status == "indeterminat"


def test_results_serialize_to_the_stored_catalan_keys() -> None:
    assert evaluate_one(ITERATED).model_dump() == {"estat": "ok", "calculat": "m/(m**2 + 1)", "detall": ""}
    assert ITERATED.model_dump()["expressio"] == "x*(m*x)/(x**2+(m*x)**2)"
