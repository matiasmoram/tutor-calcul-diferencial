"""Limits found by rules, without sympy's own, and what the rules must not decide."""

import pytest
import sympy as sp

from core.counterexamples.domain.services.deciders import one_variable
from core.counterexamples.domain.services.deciders.context import T
from core.counterexamples.domain.services.deciders.one_variable import limit

R2 = T**2 + T**4


@pytest.fixture
def without_sympy(monkeypatch: pytest.MonkeyPatch) -> None:
    def fails(*_: object) -> None:
        raise AssertionError("sympy was asked")

    monkeypatch.setattr(one_variable, "_sympy_limit", fails)


@pytest.mark.usefixtures("without_sympy")
@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (T / sp.sqrt(R2), 1),
        ((sp.sin(3 * T) - 3 * T) / T**3, sp.Rational(-9, 2)),
        ((sp.sin(T) - T + R2 * sp.sin(1 / R2)) / sp.sqrt(R2), 0),
        ((sp.exp(R2) - 1) / R2, 1),
        ((T * sp.atan(1 / R2) + T) / sp.sqrt(R2), sp.pi / 2 + 1),
        (R2 * sp.log(R2), 0),
        (R2**R2, 1),
        (sp.sqrt(T) * sp.log(T) ** 2 * sp.cos(1 / T), 0),
        (R2 * sp.floor(1 / R2), 1),
        (sp.tanh(-1 / T), -1),
        (sp.exp(-1 / T) / 3, 0),
    ],
)
def test_a_limit_by_rules(expr: sp.Expr, expected: sp.Expr | int) -> None:
    assert sp.simplify(limit(expr, T, "+").value - expected) == 0  # type: ignore[operator]


@pytest.mark.usefixtures("without_sympy")
@pytest.mark.parametrize(("expr", "towards"), [(-1 / sp.sqrt(R2), -sp.oo), (sp.exp(1 / T) / 7, sp.oo)])
def test_an_infinite_limit_by_rules(expr: sp.Expr, towards: sp.Expr) -> None:
    found = limit(expr, T, "+")
    assert found.exists is False and found.towards == towards


@pytest.mark.parametrize(
    ("expr", "value"),
    [
        (T / sp.sqrt(T**2), None),  # 1 on one side, -1 on the other
        (T * sp.log(T**2) / T, None),
        (T * sp.exp(1 / T), None),  # 0 times oo
        (T**2 * sp.exp(-1 / T**2) * sp.exp(1 / T**2), 0),
        (sp.log(1 + T**2) / T**2, 1),  # a logarithm that is small, against 1/t^2
        ((2 + sp.floor(1 / T)) * T, 1),
        # sympy joins the exponents: divided by its second factor it is not the first one.
        (sp.exp(1 / R2) * sp.exp(-(T**2) - 1 / R2), 1),
        (sp.floor(1 / T**2) * sp.sin(T), None),
    ],
)
def test_what_the_rules_alone_do_not_give(expr: sp.Expr, value: int | None) -> None:
    assert limit(expr, T).value == value
