"""The search for a point where |f| > G(r): what cannot be computed is never read as a bound that holds."""

import pytest
import sympy as sp

from core.counterexamples.domain.services.deciders.bounds import critical_points, exceeded_on_a_ridge, require_bound
from core.counterexamples.domain.services.deciders.context import R, Undecided, X, Y

TENTH = sp.Rational(1, 10)


def test_a_bound_is_required_at_a_point() -> None:
    holds = require_bound(X * Y, R)
    holds(TENTH, TENTH)
    with pytest.raises(Undecided, match="no es compleix"):
        require_bound(3 * X, R)(TENTH, TENTH)


@pytest.mark.parametrize(
    ("expr", "bound"),
    [(sp.exp(sp.exp(1 / X**2)), R), (X * Y, sp.exp(-sp.exp(1 / R**2)))],
)
def test_a_bound_that_cannot_be_computed_does_not_hold(expr: sp.Expr, bound: sp.Expr) -> None:
    with pytest.raises(Undecided, match="calcular"):
        require_bound(expr, bound)(TENTH**9, TENTH**9)


def test_a_function_with_no_value_beside_a_curve_is_not_zero_there() -> None:
    unknown = sp.log(-((X - Y) ** 2) - X**4) * (X - Y)
    with pytest.raises(Undecided, match="calcular"):
        exceeded_on_a_ridge(unknown, require_bound(unknown, R))


@pytest.mark.timeout(10)
def test_the_square_of_a_high_power_is_not_expanded() -> None:
    assert critical_points((1 + Y) ** 900 + sp.sqrt(1 + Y), Y) == []
    assert critical_points((1 + X + Y) ** 900 * sp.sqrt(1 + Y), Y) == []


def test_the_square_of_an_absolute_value_is_rational() -> None:
    assert critical_points(sp.Abs(Y - TENTH) / (1 + Y**2), Y)
