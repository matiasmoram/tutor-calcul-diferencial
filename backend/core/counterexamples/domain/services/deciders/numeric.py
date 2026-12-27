"""Numbers from sympy expressions: real values to 30 digits, and fast float functions for sampling."""

import math
from collections.abc import Callable, Mapping

import sympy as sp


def _float_sign(v: float) -> float:
    return float((v > 0) - (v < 0))


# Plain floats wherever the math module has the function (fast); mpmath only for the rest. sign is the usual
# exception to math, and with tens of thousands of sampled points an mpmath fallback costs seconds.
_FLOAT_FUNCTIONS = {"sign": _float_sign}

# Digits sympy may work with to get 30 right: 1 - cos(t^4) at t = 1e-12 cancels 96 of them.
_WORKING_DIGITS = 400


def float_function(expr: sp.Expr, args: tuple[sp.Symbol, ...]) -> Callable[..., object]:
    return sp.lambdify(args, expr, modules=[_FLOAT_FUNCTIONS, "math", "mpmath"])


def precise(e: sp.Basic, working_digits: int = _WORKING_DIGITS) -> sp.Float | None:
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


_GROWING = (sp.exp, sp.sinh, sp.cosh)
_NEEDS_EVERY_DIGIT = (sp.sin, sp.cos, sp.tan, sp.floor)
_MAX_BITS = 200_000


def _affordable(e: sp.Basic) -> bool:
    """exp(A) keeps A in its exponent and sin(A) needs every digit of A: with A = exp(10^12) either one fills the memory.
    Innermost first, so that A itself is never computed when it is not affordable."""
    if not any(n.args[0].has(*_GROWING) for n in e.atoms(*_GROWING, *_NEEDS_EVERY_DIGIT)):
        return True
    for n in sp.postorder_traversal(e):
        if isinstance(n, (*_GROWING, *_NEEDS_EVERY_DIGIT)) and n.args[0].has(*_GROWING):
            value = sp.Float(sp.N(sp.Abs(n.args[0]), 15), 15)
            _, _, exponent, bits = value._mpf_
            if exponent + bits > _MAX_BITS:
                return False
    return True


def value_at(e: sp.Expr, point: Mapping[sp.Basic, sp.Expr], working_digits: int = _WORKING_DIGITS) -> sp.Float | None:
    """The real value of e at a point given by rational numbers, to 30 digits."""
    # An exact 2^(10^12) is an integer of 10^12 bits, and sympy computes it at once: floats of 60 digits there.
    if any(not p.exp.is_number for p in e.atoms(sp.Pow)) or any(a.args[0].has(sp.log) for a in e.atoms(*_GROWING)):
        point = {s: sp.Float(sp.N(v, 60), 60) for s, v in point.items()}
    return precise(e.subs(list(point.items()), simultaneous=True), working_digits)


def number(e: sp.Basic) -> float | None:
    """A real number as a float (may be +-inf); None if it is not one (complex, nan, still symbolic)."""
    try:
        return real(sp.N(e, 30, maxn=_WORKING_DIGITS))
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
