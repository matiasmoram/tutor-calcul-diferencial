"""Values with hundreds of digits where sympy's own are slow or lose the part that matters: it looks for the factors of a
long number, multiplies e by itself, and rounds 1 + 1e-60 to 1."""

from collections.abc import Callable
from typing import Any

import mpmath
import sympy as sp

_LONG_BITS = 64
_EXPONENTIAL_DIGITS = 1000


def is_long(n: sp.Basic) -> bool:
    return isinstance(n, sp.Rational) and max(abs(n.p), n.q).bit_length() > _LONG_BITS


def bits_above_1(value: sp.Float) -> int:
    _, _, exponent, bits = value._mpf_
    return exponent + bits


def compiled(expr: sp.Expr, args: tuple[sp.Symbol, ...], digits: int) -> Callable[..., Any]:
    """expr as a function of rational numbers, computed with floats of `digits` digits; None where it has no real value."""
    f = sp.lambdify(args, expr, modules="mpmath")

    def evaluate(*values: sp.Rational) -> Any:
        with mpmath.workdps(digits):
            try:
                v = f(*(mpmath.mpf(q.p) / q.q for q in values))
            except (ArithmeticError, ValueError, TypeError):
                return None
            if isinstance(v, int):  # max(0, -1)
                v = mpmath.mpf(v)
            return v if isinstance(v, mpmath.mpf) and mpmath.isfinite(v) else None

    return evaluate


def exponential(q: Any) -> sp.Float:
    """exp(q) for a long q. mpmath multiplies e by itself too when the exponent is an integer: 1/3 is taken out of it."""
    if isinstance(q, sp.Float) and bits_above_1(q) > _EXPONENTIAL_DIGITS:
        raise OverflowError  # q has no digits left after the point, and exp(q) would have none right
    size = 0 if isinstance(q, sp.Float) else max(abs(q.p), q.q).bit_length() // 3
    with mpmath.workdps(_EXPONENTIAL_DIGITS + size):
        exact = mpmath.mpf(q) if isinstance(q, sp.Float) else mpmath.mpf(q.p) / q.q
        third = mpmath.mpf(1) / 3
        return sp.Float(mpmath.exp(exact - third) * mpmath.exp(third), _EXPONENTIAL_DIGITS)


def logarithm(q: Any, digits: int) -> sp.Float:
    """log(1 + 1e-60) is 1e-60, and sympy, which rounds the 1 + 1e-60 to 1, gives 0."""
    above_1 = sp.N(q - 1, digits)
    with mpmath.workdps(digits):
        return sp.Float(mpmath.log1p(mpmath.mpf(above_1)), digits)


def arccosine(v: Any, digits: int) -> Any:
    """acos(1 - 1e-120) is 1.4e-60, and sympy, which rounds the 1 - 1e-120 to 1, gives 0."""
    square = (1 - sp.Abs(v)) / 2
    half = 2 * sp.asin(sp.sqrt(sp.N(square, digits) if is_long(square) else square))
    return half if v > 0 else sp.pi - half
