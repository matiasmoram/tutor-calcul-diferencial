"""Numbers from sympy expressions: real values to 30 digits, and fast float functions for sampling."""

import math
from collections.abc import Callable, Mapping
from typing import Any

import sympy as sp

from core.counterexamples.domain.values.submission import GROWING, exp_depth
from core.shared.math.long_numbers import arccosine, bits_above_1, compiled, exponential, is_long, logarithm


def _float_sign(v: float) -> float:
    return float((v > 0) - (v < 0))


# Plain floats wherever the math module has the function (fast); mpmath only for the rest. sign is the usual
# exception to math, and with tens of thousands of sampled points an mpmath fallback costs seconds.
_FLOAT_FUNCTIONS = {"sign": _float_sign}

# Digits sympy may work with to get 30 right: 1 - cos(t^4) at t = 1e-12 cancels 96 of them.
WORKING_DIGITS = 400
# Far below any float: t^(1/100) or 1/sqrt(log t) still look constant at 1e-12, and here they do not. sin(1/t^2)
# needs 2000 digits to be evaluated.
DEEP_SCALE = sp.Rational(1, 10**1000)
DEEP_DIGITS = 12000


def float_function(expr: sp.Expr, args: tuple[sp.Symbol, ...]) -> Callable[..., object]:
    return sp.lambdify(args, expr, modules=[_FLOAT_FUNCTIONS, "math", "mpmath"])


def long_function(expr: sp.Expr, args: tuple[sp.Symbol, ...], digits: int) -> Callable[..., Any]:
    """The real value of expr with floats of `digits` digits: fast, and enough of them for the points next to a curve."""
    if exp_depth(expr) > 1:  # exp(exp(1/x)) fills the memory unless each step is looked at
        return lambda *values: value_at(expr, dict(zip(args, values, strict=True)))
    return compiled(expr, args, digits)


def precise(e: sp.Basic, working_digits: int = WORKING_DIGITS) -> sp.Float | None:
    """The real value of e to 30 digits, of any size (e^(10^12) is one); None if it is not a finite real number."""
    try:
        if not _affordable(e):
            return None
        value = sp.N(e, 30, maxn=working_digits)
        re, im = value.as_real_imag()
        re, im = sp.Float(re, 30), sp.Float(im, 30)
    except Exception:
        return None
    if not (re.is_finite and im.is_finite) or abs(im) > sp.Float("1e-12") * max(sp.Float(1), abs(re)):
        return None
    return re


_NEEDS_EVERY_DIGIT = (sp.sin, sp.cos, sp.tan, sp.floor)
_MAX_BITS = 200_000
_NEAR_1 = sp.Rational(1, 2)


def _affordable(e: sp.Basic) -> bool:
    """exp(A) keeps A in its exponent and sin(A) needs every digit of A: with A = exp(10^12) either one fills the memory.
    Innermost first, so that A itself is never computed when it is not affordable."""
    if not any(n.args[0].has(*GROWING) for n in e.atoms(*GROWING, *_NEEDS_EVERY_DIGIT)):
        return True
    for n in sp.postorder_traversal(e):
        if isinstance(n, (*GROWING, *_NEEDS_EVERY_DIGIT)) and n.args[0].has(*GROWING):
            value = sp.Float(sp.N(sp.Abs(n.args[0]), 15), 15)
            if bits_above_1(value) > _MAX_BITS:
                return False
    return True


def _put(e: sp.Basic, point: Mapping[sp.Basic, sp.Expr], digits: int) -> sp.Basic:
    """e with the point in it. The root, or the exponential, of a number with thousands of digits is computed here: sympy
    looks for the factors of the first, or multiplies e by itself, for minutes."""
    if e in point:
        return point[e]
    if not e.args:
        return e
    args: list[Any] = [_put(a, point, digits) for a in e.args]
    if isinstance(e, sp.Pow) and not isinstance(args[1], sp.Integer) and is_long(args[0]):
        args[0] = sp.N(args[0], digits)
    if isinstance(e, GROWING) and (is_long(args[0]) or isinstance(args[0], sp.Float)):
        grown = exponential(args[0])
        return {sp.exp: grown, sp.sinh: (grown - 1 / grown) / 2, sp.cosh: (grown + 1 / grown) / 2}[type(e)]
    if isinstance(e, sp.log) and (is_long(args[0]) or isinstance(args[0], sp.Float)) and abs(args[0] - 1) < _NEAR_1:
        return logarithm(args[0], digits)
    if isinstance(e, sp.acos):
        return arccosine(args[0], digits)
    if isinstance(e, sp.asin):
        return sp.pi / 2 - arccosine(args[0], digits)
    return e.func(*args)


def value_at(e: sp.Expr, point: Mapping[sp.Basic, sp.Expr], working_digits: int = WORKING_DIGITS) -> sp.Float | None:
    """The real value of e at a point given by rational numbers, to 30 digits."""
    # An exact 2^(10^12) is an integer of 10^12 bits, and sympy computes it at once: floats of 60 digits there.
    if any(not p.exp.is_number for p in e.atoms(sp.Pow)) or any(a.args[0].has(sp.log) for a in e.atoms(*GROWING)):
        point = {s: sp.Float(sp.N(v, 60), 60) for s, v in point.items()}
    try:
        there = _put(e, point, working_digits)
    except Exception:  # sympy has no value for it, as in `precise`
        return None
    return precise(there, working_digits)


def distance_to_origin(x: sp.Expr, y: sp.Expr) -> sp.Expr:
    squared = x**2 + y**2
    return sp.sqrt(sp.N(squared, WORKING_DIGITS) if is_long(squared) else squared)


def number(e: sp.Basic) -> float | None:
    """A real number as a float (may be +-inf); None if it is not one (complex, nan, still symbolic)."""
    try:
        return real(sp.N(e, 30, maxn=WORKING_DIGITS))
    except Exception:
        return None


def real(value: object) -> float | None:
    try:
        v = complex(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError, ZeroDivisionError):
        return None
    if math.isnan(v.real) or math.isnan(v.imag) or abs(v.imag) > 1e-12 * max(1.0, abs(v.real)):
        return None
    return v.real  # may be +-inf: a bound check counts it as a violation


def safe(fn: Callable[..., object], *args: float) -> object:
    try:
        return fn(*args)
    except Exception:
        return None
