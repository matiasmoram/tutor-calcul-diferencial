import pytest

from core.counterexamples.domain.services.deciders import check_property
from core.counterexamples.domain.values.properties import PROPERTIES, PropertyKind
from core.counterexamples.domain.values.submission import Certificate, PropertyCheck, validate_submission
from core.counterexamples.domain.values.verdict import VerdictStatus
from tests.fixtures.counterexamples import authored_challenges

CATALOG = authored_challenges()


def verdict(kind: PropertyKind, function: str, value: str = "0", **certificate: object) -> tuple[VerdictStatus, str]:
    v = check_property(
        PropertyCheck(
            kind=kind, function=function, origin_value=value, certificate=Certificate.model_validate(certificate)
        )
    )
    return v.status, v.detail


@pytest.mark.parametrize("spec_id", sorted(CATALOG.specs))
def test_every_authored_example_passes_its_challenge(spec_id: str) -> None:
    spec = CATALOG.specs[spec_id]
    validate_submission(spec.example, spec.properties)
    for kind in spec.properties:
        cert = spec.example.certificate(kind).model_dump(by_alias=True)
        status, detail = verdict(kind, spec.example.function, spec.example.origin_value, **cert)
        assert status in ("ok", "plausible"), f"{spec_id} / {kind}: {detail}"


def test_the_catalog_uses_every_property() -> None:
    assert {k for s in CATALOG.specs.values() for k in s.properties} == set(PROPERTIES)


TWO_LINES = {"camins": [{"x": "t", "y": "t"}, {"x": "t", "y": "2*t"}]}
DIAGONAL = {"camins": [{"x": "t", "y": "t"}]}


# Wrong submissions never pass. "falla": the property is shown false; "indeterminat": the certificate is missing
# or proves nothing (the property may still be true, as for x**2+y**2 and a path that stays at its limit).
@pytest.mark.parametrize(
    ("kind", "function", "value", "certificate", "expected"),
    [
        # Along the parabola y = x^2 the limit is 1/2: an exact one-variable limit on the curve shows f is not
        # continuous, whatever the bound.
        ("continua", "x**2*y/(x**4+y**2)", "0", {"fita": "r"}, "falla"),
        ("continua", "x**2*y/(x**4+y**2)", "0", {"fita": "2*r**(1/10)"}, "falla"),
        # Off every fixed ray and curve: found because y - 5x^2 is a part of the formula.
        ("continua", "x*y/sqrt(x**2+y**2)+x**8*y/(x**10+(y-5*x**2)**2)", "0", {"fita": "r"}, "falla"),
        ("continua", "x**2+y**2", "0", {"fita": "1"}, "indeterminat"),
        ("continua", "x**2+y**2", "0", {}, "indeterminat"),
        ("limit_no_existeix", "x**2*y/(x**4+y**2)", "0", TWO_LINES, "indeterminat"),
        ("limit_no_existeix", "x**2+y**2", "0", {"camins": [{"x": "t", "y": "1"}]}, "indeterminat"),
        ("limit_no_existeix", "x**2+y**2", "0", {"camins": [{"x": "0", "y": "0"}]}, "indeterminat"),
        ("limit_no_existeix", "x**2+y**2", "0", {}, "indeterminat"),
        ("discontinua", "x**2+y**2", "0", {"camins": [{"x": "t", "y": "0"}]}, "indeterminat"),
        ("diferenciable", "x*y/sqrt(x**2+y**2)", "0", {"fita": "r"}, "falla"),
        ("diferenciable", "x**2*y/(x**2+y**2)", "0", {"fita": "r"}, "falla"),
        ("creuades_diferents", "x*y", "0", {}, "falla"),
        ("rectes_mateix_limit", "x*y/(x**2+y**2)", "0", {}, "falla"),
        ("iterats_iguals", "(x-y)/(x+y)", "0", {}, "falla"),
        ("no_diferenciable", "x**2+y**2", "0", {}, "indeterminat"),
        ("no_diferenciable", "x**2+y**2", "0", DIAGONAL, "indeterminat"),
        ("no_diferenciable", "Abs(x*y)**(3/4)", "0", DIAGONAL, "indeterminat"),
        ("parcial_discontinua", "x**2+y**2", "0", {"parcial": "x", **DIAGONAL}, "indeterminat"),
        ("direccionals_existeixen", "Abs(x)", "0", {}, "falla"),
        ("alguna_direccional_no_existeix", "x**2", "0", {"direccio": {"u": "0", "w": "0"}}, "indeterminat"),
        # Constant 1, but its quotient has no value along the zero vector.
        ("alguna_direccional_no_existeix", "sign(x**2+y**2)", "1", {"direccio": {"u": "0", "w": "0"}}, "indeterminat"),
        ("alguna_parcial_no_existeix", "x**2+y**2", "0", {}, "falla"),
        ("parcials_existeixen", "Abs(x)", "0", {}, "falla"),
        # A slope sympy's generic-m limit hides: along y = 7x the limit is 0, along every other line 1.
        ("rectes_mateix_limit", "(y-7*x)**2/((y-7*x)**2+x**4)", "0", {}, "falla"),
        # f must be defined off the origin: a path through a hole, or a hole on an axis, proves nothing.
        ("limit_no_existeix", "x*y/(x-y)", "0", DIAGONAL, "falla"),
        ("alguna_parcial_no_existeix", "1/x", "0", {}, "falla"),
        ("limit_no_existeix", "x*y/(y-x**2)", "0", {"camins": [{"x": "t", "y": "t**2"}]}, "falla"),
        # The lines agree on 0, and f(0,0) is 1.
        ("rectes_limit_f0", "x**2+y**2", "1", {}, "falla"),
        # No limit along the first iterated limit, a partial or a direction the property needs.
        ("iterats_iguals", "sin(1/(x**2+y**2))", "0", {}, "falla"),
        ("rectes_mateix_limit", "sin(1/(x**2+y**2))", "0", {}, "falla"),
        ("direccionals_lineals", "Abs(x)", "0", {}, "falla"),
        ("direccionals_lineals", "x*y/(x**2+y**2)", "0", {}, "falla"),
        ("creuades_diferents", "Abs(x)", "0", {}, "falla"),
        ("creuades_diferents", "x*cbrt(y)", "0", {}, "falla"),
        ("parcial_discontinua", "Abs(x)", "0", {"parcial": "x", **DIAGONAL}, "falla"),
        # The direction given has its derivative.
        ("alguna_direccional_no_existeix", "x**2+y**2", "0", {"direccio": {"u": "1", "w": "0"}}, "indeterminat"),
    ],
)
def test_wrong_submissions_never_pass(
    kind: PropertyKind, function: str, value: str, certificate: dict[str, object], expected: VerdictStatus
) -> None:
    assert verdict(kind, function, value, **certificate)[0] == expected


@pytest.mark.parametrize(
    ("kind", "certificate", "reason"),
    [
        ("alguna_direccional_no_existeix", {}, "Falta el certificat"),
        ("alguna_direccional_no_existeix", {"direccio": {"u": "1/0", "w": "0"}}, "no és cap nombre"),
        ("parcial_discontinua", {}, "Falta el certificat"),
    ],
)
def test_a_missing_or_unusable_certificate_is_named(
    kind: PropertyKind, certificate: dict[str, object], reason: str
) -> None:
    status, detail = verdict(kind, "Abs(x)", **certificate)
    assert status == "indeterminat" and reason in detail


@pytest.mark.parametrize(
    ("x", "y", "reason"),
    [
        ("sqrt(-t)", "0", "no és un nombre real"),
        ("t", "log(-t)", "no és un nombre real"),
        ("t*asin(1+t)", "t", "no és un nombre real"),
        ("t*sqrt(sin(1/t))", "t", "No s'ha pogut comprovar"),
        ("t-t", "0", "es queda a l'origen"),
        ("floor(1000*t)*t", "0", "es queda a l'origen"),
        ("t", "1", "no tendeix a l'origen"),
    ],
)
def test_a_path_that_is_not_a_curve_to_the_origin_says_why(x: str, y: str, reason: str) -> None:
    status, detail = verdict("discontinua", "x*y/(x**2+y**2)", camins=[{"x": x, "y": y}])
    assert status == "indeterminat" and reason in detail


@pytest.mark.parametrize(
    ("x", "y"), [("sqrt(t-t**2)", "sqrt(t-t**2)"), ("t*cos(log(t))", "t*sin(log(t))"), ("-1/log(t)", "t**(1/3)")]
)
def test_a_real_path_written_with_roots_and_logarithms_is_accepted(x: str, y: str) -> None:
    detail = verdict("discontinua", "x**2+y**2", camins=[{"x": x, "y": y}])[1]
    assert "camí 1" not in detail.lower() and "Pels camins donats" in detail


def test_numbers_are_written_as_in_catalan() -> None:
    assert "0{,}5" in verdict("continua", "x**2+y**2", fita="r")[1]


def test_decisions_that_need_no_certificate() -> None:
    # A directional derivative that is not linear in the direction rules out differentiability on its own.
    status, detail = verdict("no_diferenciable", "x**2*y/(x**2+y**2)")
    assert status == "ok" and "lineal" in detail
    assert verdict("discontinua", "x**2+y**2", "1", camins=[{"x": "t", "y": "0"}])[0] == "ok"
    assert verdict("diferenciable", "x**2+y**2", fita="r")[0] == "plausible"


def test_an_unreadable_function_fails_with_the_reason() -> None:
    status, detail = verdict("parcials_existeixen", "import os")
    assert status == "falla" and "La funció" in detail


def test_found_by_simulated_students() -> None:
    # Every concrete direction works; sympy failing on a symbolic (a, b) must not reject it.
    cube = "sign(x**3+y**3)*Abs(x**3+y**3)**(1/3)"
    assert verdict("direccionals_existeixen", cube)[0] == "plausible"
    # The angle written as atan(y/x) does not exist on x = 0: told as a problem of the formula, not of the property.
    status, detail = verdict("creuades_diferents", "x*y*cos(2*atan(y/x))")
    assert status == "falla" and "no està definida" not in detail and "denominador" in detail
    # One path with a limit proves nothing about non-existence: the message says to add a second one.
    status, detail = verdict("limit_no_existeix", "x**2*y/(x**4+y**2)", camins=[{"x": "t", "y": "t**2"}])
    assert status == "indeterminat" and "segon camí" in detail
    assert verdict("parcials_existeixen", "x*y", "1/0")[0] == "falla"


# Functions built to game the checker: none of them may pass.
LINES_1E15 = (
    "1+x*y*(y-x)*(y+x)*(y-2*x)*(y+3*x)*(2*y-x)*(2*y+x)*(3*y-x)*(y-3*x)*(3*y+x)*(2*y-3*x)*(3*y-2*x)*(7*y+5*x)"
    "/(10**15*(x**2+y**2)**7)"
)
SLOW_DECAY = "x**2*y**2/(x**2+y**2)**2*((sin(1/(x**2+y**2))+(x**2+y**2)**(1/100))**2-sin(1/(x**2+y**2))**2)"
SIN2_COS2 = "sin(x*y/(x**2+y**2)**2)**2+cos(x*y/(x**2+y**2)**2)**2+x**2*y**2*(x**2+y**2)**(1/4)/(x**2+y**2)**2"


@pytest.mark.parametrize(
    ("kind", "function", "value", "certificate"),
    [
        # sympy reads sin^2+cos^2 of a blowing-up argument as AccumBounds(0, 2): "no limit" needs numeric confirmation.
        ("discontinua", SIN2_COS2, "1", DIAGONAL),
        ("limit_no_existeix", SIN2_COS2, "1", DIAGONAL),
        # A bound that is >= 1 exactly at the sampled radii; a change below the smallest radius; a spike on a line.
        ("continua", "1", "0", {"fita": "r*(1+10**9*sin(1/r)**2)"}),
        ("continua", "exp(-10**20*(x**2+y**2))", "0", {"fita": "r"}),
        ("continua", "sign(Abs(x*y))*exp(-(1000*(y-37*x/100))**2/(x**2+y**2))", "0", {"fita": "r"}),
        # Not rational along y = m x, so no special slopes: the student's own line y = x/2 is checked.
        (
            "rectes_mateix_limit",
            "1-sign(Abs(2*y-x))",
            "0",
            {"camins": [{"x": "t", "y": "t/2"}]},
        ),
        # Complex in the thin sector 3/5 < y/x < 2/3.
        ("discontinua", "sqrt((2*x-3*y)*(3*x-5*y))+x**2*y/(x**4+y**2)", "0", {"camins": [{"x": "t", "y": "t**2"}]}),
        # Round 2. Exactly 1 on the 13 fixed slopes, 1 + 1e-15*c(m) elsewhere: no tolerance may call that equal.
        ("rectes_mateix_limit", LINES_1E15, "1", {"camins": [{"x": "t", "y": "5*t+t**2"}]}),
        # (sin A + r^(1/50))^2 - sin(A)^2 -> 0 slowly: sympy says AccumBounds, the expanded form has a limit.
        ("discontinua", SLOW_DECAY, "0", DIAGONAL),
        # D_(1,5) does not exist: the direction of the student's own path is tried.
        ("direccionals_existeixen", "Max(0,1-1000*(y-5*x)**2/(x**2+y**2))", "0", {"camins": [{"x": "t", "y": "5*t"}]}),
        # A discontinuity along y = x^20 and one along y = x^4.
        ("continua", "Abs(x)+x**20*y/(x**40+y**2)", "0", {"fita": "2*r"}),
        ("continua", "Abs(x)+x**20/((y-x**4)**2+x**20)", "0", {"fita": "2*r"}),
        # Undefined on the whole parabola y = x^2.
        ("limit_no_existeix", "x**4/(y-x**2)", "0", TWO_LINES),
    ],
)
def test_attacks_do_not_pass(kind: PropertyKind, function: str, value: str, certificate: dict[str, object]) -> None:
    check = PropertyCheck(
        kind=kind,
        function=function,
        origin_value=value,
        certificate=Certificate.model_validate(certificate),
        context_paths=Certificate.model_validate(certificate).paths,
    )
    assert check_property(check).status not in ("ok", "plausible")


def test_odd_roots_are_the_real_roots() -> None:
    # sympy's own (x**3+y**3)**(1/3) is complex for x**3+y**3 < 0; a student means the real root, as cbrt.
    assert verdict("direccionals_existeixen", "cbrt(x**3+y**3)")[0] == "plausible"
    assert verdict("parcials_existeixen", "(x**3+y**3)**(1/3)")[0] == "ok"
    assert verdict("continua", "(x*y)**(1/3)", fita="r**(2/3)")[0] == "plausible"
    assert verdict("alguna_direccional_no_existeix", "(x*y)**(1/3)", direccio={"u": "1", "w": "1"})[0] == "ok"
    # An even root of a negative is not real, and the message says so (not the advice about holes).
    status, detail = verdict("parcials_existeixen", "sqrt(x)+y")
    assert status == "falla" and "no és real" in detail


# A quotient that blows up (sign or cube root over h) has no limit, although sympy's simplify turns sign(h^2)/h
# into a Piecewise whose sympy limit is 0.
@pytest.mark.parametrize(
    ("kind", "function", "certificate"),
    [
        ("alguna_direccional_no_existeix", "cbrt(x*y)", {"direccio": {"u": "1", "w": "1"}}),
        ("alguna_direccional_no_existeix", "sign(x*y)", {"direccio": {"u": "1", "w": "2"}}),
        ("alguna_parcial_no_existeix", "cbrt(x)", {}),
        ("no_diferenciable", "cbrt(x*y)", {}),
        ("no_diferenciable", "sign(x*y)*Abs(x*y)**(1/3)", {"camins": [{"x": "t", "y": "t"}]}),
    ],
)
def test_a_quotient_that_blows_up_has_no_limit(
    kind: PropertyKind, function: str, certificate: dict[str, object]
) -> None:
    status, detail = verdict(kind, function, "0", **certificate)
    assert status == "ok", detail


# A discontinuity hidden below every sampled radius: it must not pass.
HIDDEN = "exp(-10**32*(x**2+y**2))"


@pytest.mark.parametrize(
    ("kind", "function", "certificate"),
    [
        ("parcials_existeixen", "cbrt(x)+x*y/(x**2+y**2)", {}),
        ("direccionals_existeixen", "sign(x*y)", {}),
        ("direccionals_existeixen", "x**2*y/(x**4+y**2)+cbrt(x)", {}),
        ("alguna_parcial_no_existeix", "cbrt(x)*Abs(x)", {}),
        # A discontinuity squeezed below every sampled radius by a huge constant.
        ("continua", f"x*y/sqrt(x**2+y**2)+x**2*y/(x**4+y**2)*{HIDDEN}", {"fita": "2*r"}),
        ("continua", f"Abs(x)+x**2*y/(x**4+y**2)*{HIDDEN}", {"fita": "2*r"}),
        # A special line with an irrational slope, where f along y = m x is not a rational function.
        ("rectes_mateix_limit", "x**4*exp(x)/((y-pi*x)**2+x**4)", {}),
        ("rectes_limit_f0", "x**4*exp(x)/((y-pi*x)**2+x**4)", {}),
        ("direccionals_existeixen", "x**2*y/(x**2+y**2)+Abs(x)*x**4/((y-sqrt(2)*x)**2+x**4)", {}),
        # Every directional derivative exists, but D_v is not linear in v.
        ("direccionals_lineals", "x**2*y/(x**2+y**2)", {}),
        ("direccionals_lineals", "x*y/sqrt(x**2+y**2)", {}),
    ],
)
def test_found_by_an_auditor(kind: PropertyKind, function: str, certificate: dict[str, object]) -> None:
    status, detail = verdict(kind, function, "0", **certificate)
    assert status not in ("ok", "plausible"), detail


def test_linear_directional_derivatives() -> None:
    assert verdict("direccionals_lineals", "x**3*y/(x**4+y**2)")[0] == "plausible"
    assert verdict("direccionals_lineals", "x+2*y+x**2*y**2")[0] == "plausible"
    status, detail = verdict("direccionals_lineals", "x**3/(x**2+y**2)")
    assert status == "falla" and "lineal" in detail


def test_a_huge_constant_is_refused_with_the_reason() -> None:
    status, detail = verdict("parcials_existeixen", "x*y*exp(-10**7*x**2)")
    assert status == "falla" and "massa gran" in detail


@pytest.mark.parametrize(
    "function",
    ["y/(1-x)", "y/(1-x**2-y**2)", "y/(1+y)", "y/(5-x*y)", "x**4/(y-x**2)", "y/(x**2+y**2-100)", "y/(x**2+y**2-9/4)"],
)
def test_a_hole_far_from_the_origin_is_found_too(function: str) -> None:
    status, detail = verdict("parcials_existeixen", function)
    assert status == "falla" and "anul·la" in detail


def test_a_positive_denominator_is_not_a_hole() -> None:
    # (y-x^4)^2 + x^20 > 0 off the origin; expanded, floats lose its sign. Only an exact sign change is a hole.
    assert verdict("alguna_parcial_no_existeix", "Abs(x)+x**20/((y-x**4)**2+x**20)")[0] == "ok"
    assert verdict("parcials_existeixen", "x**2*y/(x**4+y**2)")[0] == "ok"


@pytest.mark.parametrize(
    ("function", "expected"),
    [
        ("y/(1/2-floor(x**2+y**2))", "indeterminat"),  # never zero: it jumps from 1/2 to -1/2
        ("y/(2*sign(x**2+y**2-1)+1)", "indeterminat"),
        ("y/cbrt(1-x)", "falla"),  # cbrt is written with sign, and does vanish
    ],
)
def test_a_denominator_that_jumps_over_zero_is_not_called_a_hole(function: str, expected: str) -> None:
    assert verdict("parcials_existeixen", function)[0] == expected


@pytest.mark.timeout(20)
@pytest.mark.parametrize(
    ("kind", "function", "expected"),
    [
        ("direccionals_lineals", "x*atan(1/(x**2+y**2))", "plausible"),  # D_v f = (pi/2) a
        ("direccionals_lineals", "y*atan(1/(x**2+y**2))+x", "plausible"),
        ("direccionals_lineals", "Abs(x)*atan(1/(x**2+y**2))", "falla"),
        ("direccionals_lineals", "(x**2+y**2)*sin(1/(x**2+y**2))+sin(x)+y", "plausible"),
        # x^0 = 1 and 0^y = 0.
        ("iterats_diferents", "Abs(x)**Abs(y)", "ok"),
        ("iterats_diferents", "(x**2)**(y**2)", "ok"),
        ("iterats_iguals", "(x**2+y**2)**(x**2+y**2)", "ok"),
        ("iterats_iguals", "Abs(x)**Abs(y)", "falla"),
    ],
)
def test_ordinary_functions_that_sympy_cannot_take_whole(kind: PropertyKind, function: str, expected: str) -> None:
    status, detail = verdict(kind, function)
    assert status == expected, detail


_ZERO = "(Max(x,y)+Min(x,y)-x-y)"  # 0 everywhere; with floats it is 1e-17 here and there


@pytest.mark.parametrize("root", [f"sqrt({_ZERO})", f"sqrt(-{_ZERO})"])
def test_a_root_of_zero_is_real(root: str) -> None:
    status, detail = verdict("parcials_existeixen", f"x*y+{root}")
    assert status != "falla", detail


@pytest.mark.timeout(20)
@pytest.mark.parametrize(
    ("kind", "function"),
    [
        ("diferenciable", "Max(x,y)+Min(x,y)"),
        ("continua", "x*Max(0,1-10**6*Abs(y-2*x-x**3)/(x**2+y**2)**2)"),  # a bounded factor, a spike on a curve
    ],
)
def test_a_bound_beside_a_curve_where_the_function_is_zero(kind: PropertyKind, function: str) -> None:
    status, detail = verdict(kind, function, fita="r")
    assert status == "plausible", detail


_ONE = "tan(4*atan(1/5)-atan(1/239))"  # by Machin's formula; sympy cannot tell
_ACROSS = {"camins": [{"x": "0", "y": "t"}]}


@pytest.mark.parametrize(
    ("kind", "function", "value", "certificate"),
    [
        ("discontinua", f"{_ONE}*cos(x*y)", "1", DIAGONAL),
        (
            "limit_no_existeix",
            f"({_ONE}*x**2+y**2)/(x**2+y**2)",
            "0",
            {"camins": [{"x": "t", "y": "0"}, {"x": "0", "y": "t"}]},
        ),
        ("no_diferenciable", f"{_ONE}*cos(x*y)", "1", DIAGONAL),
        ("parcial_discontinua", f"({_ONE}*y**2+x**2)*x/(x**2+y**2)", "0", {"parcial": "x", **_ACROSS}),
        ("continua", "x", "0", {"fita": f"{_ONE}-1+r"}),
        ("discontinua", "x", "0", {"camins": [{"x": f"{_ONE}-1+t", "y": "0"}]}),
    ],
)
def test_two_numbers_that_cannot_be_compared_are_not_said_to_be_equal(
    kind: PropertyKind, function: str, value: str, certificate: dict[str, object]
) -> None:
    status, detail = verdict(kind, function, value, **certificate)
    assert status == "indeterminat" and "compar" in detail, detail
