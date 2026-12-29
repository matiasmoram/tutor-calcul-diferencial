"""Real roots of a polynomial in one variable, to hundreds of digits."""

from typing import Any

import mpmath
import sympy as sp

ROOT_DIGITS = 800
_MP = mpmath.MPContext()
_MP.dps = ROOT_DIGITS + 20
_MAX_STEPS = 5000


def real_roots(e: sp.Expr, var: sp.Symbol) -> list[sp.Expr]:
    """As rational numbers with ROOT_DIGITS digits. A coefficient such as sqrt(2) is taken with that many."""
    p: Any = sp.Poly([to_rational(c) for c in sp.Poly(e, var).all_coeffs()], var, domain="QQ")
    if p.degree() < 1:
        return []
    p = p.sqf_part()
    # sympy isolates each root exactly, but its own refinement halves the interval thousands of times. fast=True rescales
    # the polynomial at each step: without it, roots of sizes 1e-8 and 1e-4 together take minutes.
    return [low if low == high else _refined(p, low, high) for (low, high), _ in p.intervals(fast=True)]


def to_rational(v: sp.Expr) -> sp.Expr:
    return v if v.is_Rational else sp.Rational(str(sp.N(v, ROOT_DIGITS)))


def _refined(p: Any, low: Any, high: Any) -> sp.Expr:
    """The only root of p in the open interval, which has 0 outside or at an end: Newton, kept inside the interval."""
    if high <= 0:
        mirrored = sp.Poly(p.as_expr().subs(p.gen, -p.gen), p.gen)
        return -_refined(mirrored, -high, -low)
    # Exact: `low` may be another root of p, and p rounded is not 0 there.
    rises = (p.eval(low) or p.diff().eval(low)) < 0
    f, slope = ([_float(c) for c in q.all_coeffs()] for q in (p, p.diff()))
    a, b = _float(low), _float(high)
    x = _between(a, b)
    for _ in range(_MAX_STEPS):
        value = _MP.polyval(f, x)
        if value == 0:
            break
        if (value < 0) == rises:
            a = x
        else:
            b = x
        steepness = _MP.polyval(slope, x)
        following = x - value / steepness if steepness else a
        if abs(following - x) <= x * _MP.mpf(10) ** -ROOT_DIGITS:
            break
        x = following if a < following < b <= 2 * a else _between(a, b)
    return sp.Rational(_MP.nstr(x, ROOT_DIGITS))


def _between(a: Any, b: Any) -> Any:
    """A point that halves the exponent when the ends have different ones: a root may be 1e-60 in (0, 1)."""
    if a == 0:
        return b * _MP.mpf(2) ** -64
    return _MP.sqrt(a * b) if b > 2 * a else (a + b) / 2


def _float(q: sp.Rational) -> Any:
    return _MP.mpf(q.p) / q.q
