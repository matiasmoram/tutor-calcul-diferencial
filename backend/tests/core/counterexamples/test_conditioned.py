"""Tema 6: properties of f conditioned to M = {y = x^2}. Wrong submissions never pass."""

import pytest

from core.counterexamples.domain.services.deciders import check_property
from core.counterexamples.domain.values.properties import PropertyKind
from core.counterexamples.domain.values.submission import Certificate, PropertyCheck


def status(kind: PropertyKind, function: str, value: str = "0", **certificate: object) -> str:
    cert = Certificate.model_validate(certificate)
    return check_property(PropertyCheck(kind=kind, function=function, origin_value=value, certificate=cert)).status


@pytest.mark.parametrize(
    ("kind", "function", "expected"),
    [
        ("minim_condicionat", "x", "falla"),  # changes sign
        ("minim_condicionat", "y-x**2", "falla"),  # constant on M: not strict
        ("minim_condicionat", "1-cos(x)", "ok"),
        ("minim_condicionat", "x**2*sin(1/(x**2+y**2))", "indeterminat"),
        ("maxim_condicionat", "y", "falla"),
        ("no_extrem_condicionat", "y-x**2", "falla"),  # constant: a (non strict) extremum
        ("no_extrem_condicionat", "y-x**2+x**3", "ok"),
        ("lagrange_critic", "x+y", "falla"),
        ("classe_c2", "Abs(x)", "indeterminat"),
        ("classe_c2", "x**4/(x**2+y**2)", "indeterminat"),
        ("classe_c2", "x**2+1", "falla"),  # f(0,0) = 0: not continuous
        ("classe_c2", "x/(1+y**2)", "ok"),
        ("hessiana_f_positiva", "x*y", "falla"),
        ("hessiana_lagrange_nulla", "x**2", "falla"),
        ("hessiana_lagrange_indefinida", "y+y**2", "falla"),
        ("gradient_nul", "x**2+y**2", "ok"),
        ("gradient_nul", "y", "falla"),
        ("gradient_no_nul", "x**2", "falla"),
        # A side of M where the sign comes from an absolute value.
        ("minim_condicionat", "Abs(x)", "ok"),
        ("no_extrem_condicionat", "x*Abs(x)", "ok"),
        ("maxim_condicionat", "-Abs(x)**3", "ok"),
        # Decimals are the numbers written: these coefficients are exactly 0.
        ("gradient_nul", "(0.1+0.2-0.3)*x", "ok"),
        ("no_extrem_condicionat", "(0.1+0.2-0.3)*x+x**2", "falla"),
        ("minim_condicionat", "x**2+0.3*y-0.1*y-0.2*y-x**2", "falla"),
        # A 0 that is not written as one.
        ("gradient_no_nul", "(sqrt(2)*sqrt(3)-sqrt(6))*x", "falla"),
        ("gradient_no_nul", "(sin(1)**2+cos(1)**2-1)*x", "falla"),
        ("hessiana_f_positiva", "(sqrt(5+2*sqrt(6))-sqrt(2)-sqrt(3))*x**2", "falla"),
    ],
)
def test_on_the_variety(kind: PropertyKind, function: str, expected: str) -> None:
    assert status(kind, function) == expected


def test_a_free_extremum_is_refuted_only_by_values_on_both_sides() -> None:
    axes = [{"x": "t", "y": "0"}, {"x": "0", "y": "t"}]
    assert status("no_extrem_lliure", "x**2-y**2", camins=axes) == "ok"
    assert status("no_extrem_lliure", "x**2+y**2", camins=axes) == "indeterminat"
    assert status("no_extrem_lliure", "x**2-y**2") == "indeterminat"
