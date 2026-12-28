"""The numbers near 0 against a limit that sympy gives: they never prove one, and they can stop a wrong one."""

import math

import sympy as sp

from core.counterexamples.domain.services.deciders.numeric import (
    DEEP_DIGITS,
    DEEP_SCALE,
    WORKING_DIGITS,
    number,
    value_at,
)
from core.counterexamples.domain.values.submission import exp_depth

_PARAMETER_VALUES = (sp.Rational(3, 7), sp.Rational(-5, 11))


def signs(side: str) -> tuple[int, ...]:
    return {"+": (1,), "-": (-1,)}.get(side, (1, -1))


_WINDOW = tuple(sp.Rational(w, 100) for w in (100, 121, 143, 167, 194))
_SCALES = tuple(sp.Rational(1, 10**k) for k in (3, 6, 9, 12))


def _window(expr: sp.Expr, var: sp.Symbol, side: str, scale: sp.Expr) -> list[sp.Float] | None:
    """f across [scale, 2 scale], on the sides asked for; None if it is not real at some point."""
    digits = DEEP_DIGITS if scale == DEEP_SCALE else WORKING_DIGITS
    values = [value_at(expr, {var: sign * w * scale}, digits) for sign in signs(side) for w in _WINDOW]
    return None if None in values else [v for v in values if v is not None]


def numerically_unsettled(expr: sp.Expr, var: sp.Symbol, side: str) -> bool:
    """f near 0 keeps a spread that does not shrink: across the window [s, 2s] (both sides when two-sided) the values
    differ at every scale s, and as much at the smallest scale as at the largest. A jump, an oscillation like
    sin(1/t) and a blow-up all qualify; a slow convergence, or an identity sympy did not see, does not."""
    params = sorted(expr.free_symbols - {var}, key=str)
    # exp(exp(1/t)) has no value that fits in memory at the deep scale.
    scales = (*_SCALES, DEEP_SCALE) if exp_depth(expr) < 2 else _SCALES
    for p_value in _PARAMETER_VALUES:
        fixed = expr.subs([(p, p_value) for p in params])
        spreads: list[sp.Expr] = []
        for scale in scales:
            values = _window(fixed, var, side, scale)
            if values is None:
                return False
            spread = max(values) - min(values)
            if not spread > sp.Float("1e-6") * max(sp.Float(1), min(abs(v) for v in values)):
                return False
            spreads.append(spread)
        if not spreads[-1] >= spreads[0] / 10:
            return False
    return True


_EPSILONS = (sp.Rational(1, 10**9), sp.Rational(1, 10**12))


def _settled(a: sp.Float, b: sp.Float) -> bool:
    return bool(abs(a - b) <= 1e-6 * max(1.0, abs(b)))


def numerically_elsewhere(expr: sp.Expr, var: sp.Symbol, side: str, value: sp.Expr) -> bool:
    """sympy can return a wrong finite limit (with atan(y/x) it loses a sign). Cross-check: with the parameters fixed
    to sample values, f near 0 settles (two scales agree) on a number other than sympy's, blows up (|f| large and
    growing between the two scales, as h^(-1/3) does), or is as far from it at the deep scale as at 1e-12. Slow
    convergence (1/log) is none of these."""
    params = sorted((expr.free_symbols | value.free_symbols) - {var}, key=str)
    for p_value in _PARAMETER_VALUES:
        fixed = expr.subs([(p, p_value) for p in params])
        target = number(value.subs([(p, p_value) for p in params]))
        if target is None or not math.isfinite(target):
            continue
        tolerance = 1e-3 * max(1.0, abs(target))
        for sign in signs(side):
            near = [value_at(fixed, {var: sign * eps}) for eps in _EPSILONS]
            if near[0] is None or near[1] is None:
                continue
            a, b = near[0], near[1]
            if abs(b - target) <= tolerance:
                continue
            if _settled(a, b) or (abs(b) > 1e3 * max(1.0, abs(target)) and abs(b) > 2 * abs(a)):
                return True
            deep = _window(fixed, var, "+" if sign > 0 else "-", DEEP_SCALE) if exp_depth(expr) < 2 else None
            if deep and max(abs(v - target) for v in deep) > abs(b - target) / 2:
                return True
    return False
