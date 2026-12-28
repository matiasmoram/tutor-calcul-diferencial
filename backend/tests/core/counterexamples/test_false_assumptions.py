"""One group of cases per assumption that made the checker answer wrongly, each with neighbours of the case that showed
it. The true answers were worked out by hand."""

import pytest

from core.counterexamples.domain.services.deciders import check_property
from core.counterexamples.domain.values.properties import PropertyKind
from core.counterexamples.domain.values.submission import Certificate, Path, PropertyCheck

SECTOR = "(y-2*x)*(y-3*x)"  # negative for the slopes 2 < m < 3
NARROW = "(y-2*x)*(y-21*x/10)"
STEEP = "(y-4*x)*(y-5*x)"
CUBIC = "(y**3-3*x**2*y+x**3)"  # three real slopes, with complex numbers in their radicals
OTHER_CUBIC = "(y**3-4*x**2*y+x**3)"
QUINTIC = "(y**5-5*x**4*y+x**5)"
SCHWARZ = "x*y*(x**2-y**2)/(x**2+y**2)"

type Case = tuple[PropertyKind, str, str, dict[str, object]]


def paths(*pairs: tuple[str, str]) -> dict[str, object]:
    return {"camins": [{"x": x, "y": y} for x, y in pairs]}


def bound(g: str) -> dict[str, object]:
    return {"fita": g}


def status(kind: PropertyKind, function: str, value: str = "0", *also: Path, **certificate: object) -> str:
    cert = Certificate.model_validate(certificate)
    return check_property(
        PropertyCheck(
            kind=kind, function=function, origin_value=value, certificate=cert, context_paths=[*cert.paths, *also]
        )
    ).status


# sign(0) = 0 is not the limit of sign(x): the derivative of |x| sign(x), which is x, came out 0 at the origin.
CORNERS_TRUE: list[Case] = [
    ("gradient_no_nul", "Abs(x)*sign(x)", "0", {}),
    ("gradient_no_nul", "cbrt(x)**2*cbrt(x)", "0", {}),
    ("gradient_no_nul", "sign(y)*Abs(y)+x**2", "0", {}),
    ("hessiana_f_positiva", "cbrt(x)**6+y", "0", {}),
    ("hessiana_f_positiva", "Abs(x)*sign(x)*sin(x)", "0", {}),
    ("hessiana_lagrange_indefinida", "cbrt(x)**3*y", "0", {}),
    ("hessiana_lagrange_nulla", "cbrt(y)**3-x**2", "0", {}),
    ("hessiana_lagrange_nulla", "Abs(x)**3+y-x**2", "0", {}),
    ("gradient_nul", "exp(Abs(x)**3)", "1", {}),
    ("classe_c2", "Abs(x)**3*y+cbrt(x)**3", "0", {}),
]
CORNERS_FALSE: list[Case] = [
    ("gradient_nul", "cbrt(x)**3", "0", {}),
    ("gradient_nul", "cbrt(x-2*y)**3", "0", {}),
    ("gradient_nul", "x*sign(x)**2", "0", {}),
    ("gradient_nul", "sign(y)*Abs(y)+x**2", "0", {}),
    ("lagrange_critic", "y+cbrt(x)**3", "0", {}),
    ("lagrange_critic", "cbrt(x)**3*exp(y)", "0", {}),
    ("hessiana_semidefinida", "-cbrt(y)**6", "0", {}),
    ("hessiana_semidefinida", "cbrt(x*y)**3", "0", {}),
    ("hessiana_lagrange_nulla", "x**2*sign(x)**2+y**2", "0", {}),
]

HOLDS = [
    *CORNERS_TRUE,
]
DOES_NOT_HOLD = [
    *CORNERS_FALSE,
]


@pytest.mark.timeout(25)
@pytest.mark.parametrize(("kind", "function", "value", "certificate"), HOLDS)
def test_what_holds_is_shown(kind: PropertyKind, function: str, value: str, certificate: dict[str, object]) -> None:
    assert status(kind, function, value, **certificate) in ("ok", "plausible")


@pytest.mark.timeout(25)
@pytest.mark.parametrize(("kind", "function", "value", "certificate"), DOES_NOT_HOLD)
def test_what_does_not_hold_never_passes(
    kind: PropertyKind, function: str, value: str, certificate: dict[str, object]
) -> None:
    assert status(kind, function, value, **certificate) in ("falla", "indeterminat")
