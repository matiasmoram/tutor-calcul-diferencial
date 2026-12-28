"""Values next to 0, where sympy rounds away the part that matters or works for minutes."""

import pytest
import sympy as sp

from core.counterexamples.domain.services.deciders.context import X, Y
from core.counterexamples.domain.services.deciders.numeric import long_function, value_at
from core.counterexamples.domain.services.deciders.wording import decimal

TINY = sp.Rational(1, 10**60)


@pytest.mark.parametrize(
    ("expr", "expected"),
    [
        (sp.log(1 + X) / X, 1),
        (sp.acos(1 / (1 + X**2)) / X, sp.sqrt(2)),
        (sp.sqrt(X**2 + X**4) / X, 1),
        (sp.exp(1 / X) * sp.exp(-1 / X), 1),
        (sp.exp(-1 / X**2) / X, 0),
    ],
)
def test_a_value_next_to_0_keeps_its_digits(expr: sp.Expr, expected: sp.Expr | int) -> None:
    value = value_at(expr, {X: TINY})
    assert value is not None and abs(value - expected) < sp.Float("1e-25")


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (0.5, "0{,}5"),
        (10**6, "10^{6}"),
        (3.2e-7, "3{,}2\\cdot10^{-7}"),
        (-9.424, "-9{,}42"),
        (0, "0"),
        (sp.Rational(-1, 10**18), "-10^{-18}"),
    ],
)
def test_numbers_as_a_catalan_reader_writes_them(value: sp.Expr | float, shown: str) -> None:
    assert decimal(value) == shown


def test_an_integer_value_is_a_value() -> None:
    # In mpmath max(0, x) is the integer 0 for x < 0: it was read as "no value".
    positive_part = long_function(sp.Max(0, X) + 0 * Y, (X, Y), 50)
    assert positive_part(-TINY, TINY) == 0
    assert long_function(sp.log(X), (X, Y), 50)(-TINY, TINY) is None
