"""The numbers near 0 against a limit that sympy gives: they never prove one, and they can stop a wrong one."""

import math
from collections.abc import Iterator

import sympy as sp

from core.counterexamples.domain.services.deciders.numeric import (
    DEEP_DIGITS,
    DEEP_SCALE,
    WORKING_DIGITS,
    number,
    value_at,
)
from core.counterexamples.domain.values.submission import exp_depth

# A parameter as near 0 as one likes. Any other symbol left in a limit is a parameter with one fixed value.
SMALL = sp.Dummy("p", positive=True)
# For SMALL, values far below the numbers that a formula may be written with (see `core.shared.math.sizes`).
_PARAMETER_VALUES = (
    (sp.Rational(3, 7), sp.Rational(1, 7 * 10**20)),
    (sp.Rational(-5, 11), sp.Rational(1, 11 * 10**24)),
)


def _parameters(free: set[sp.Basic]) -> Iterator[tuple[dict[sp.Basic, sp.Expr], sp.Expr]]:
    """Sample values for the parameters, and the scale of the variable: far below SMALL, when it is there."""
    for value, small in _PARAMETER_VALUES:
        yield {p: small if p == SMALL else value for p in free}, small if SMALL in free else sp.Integer(1)


def signs(side: str) -> tuple[int, ...]:
    return {"+": (1,), "-": (-1,)}.get(side, (1, -1))


_WINDOW = tuple(sp.Rational(w, 100) for w in (100, 121, 143, 167, 194))
_SCALES = tuple(sp.Rational(1, 10**k) for k in (3, 6, 9, 12))


def _window(expr: sp.Expr, var: sp.Symbol, side: str, scale: sp.Expr, unit: sp.Expr) -> list[sp.Float] | None:
    """f across [scale, 2 scale], in units, on the sides asked for; None if it is not real at some point."""
    digits = DEEP_DIGITS if scale == DEEP_SCALE else WORKING_DIGITS
    values = [value_at(expr, {var: sign * w * scale * unit}, digits) for sign in signs(side) for w in _WINDOW]
    return None if None in values else [v for v in values if v is not None]


def numerically_unsettled(expr: sp.Expr, var: sp.Symbol, side: str) -> bool:
    """f near 0 keeps a spread that does not shrink: across the window [s, 2s] (both sides when two-sided) the values
    differ at every scale s, and as much at the smallest scale as at the largest. A jump, an oscillation like
    sin(1/t) and a blow-up all qualify; a slow convergence, or an identity sympy did not see, does not."""
    # exp(exp(1/t)) has no value that fits in memory at the deep scale.
    scales = (*_SCALES, DEEP_SCALE) if exp_depth(expr) < 2 else _SCALES
    for parameters, unit in _parameters(expr.free_symbols - {var}):
        fixed = expr.subs(list(parameters.items()))
        spreads: list[sp.Expr] = []
        for scale in scales:
            values = _window(fixed, var, side, scale, unit)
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


def _settled(a: sp.Float, b: sp.Float, target: sp.Float) -> bool:
    """The two values agree with each other far better than with the target, however small all of them are: f stays at 1e-8
    and the target is 0. As slow a convergence as t^(1/1000) moves more than that."""
    gap = abs(b - target)
    return bool(gap > sp.Float("1e-30") * max(sp.Float(1), abs(target)) and abs(a - b) <= sp.Float("1e-6") * gap)


def numerically_elsewhere(expr: sp.Expr, var: sp.Symbol, side: str, value: sp.Expr) -> bool:
    """sympy can return a wrong finite limit (with atan(y/x) it loses a sign). Cross-check: with the parameters fixed
    to sample values, f near 0 settles (two scales agree) on a number other than sympy's, blows up (|f| large and
    growing between the two scales, as h^(-1/3) does), or is as far from it at the deep scale as at 1e-12. Slow
    convergence (1/log) is none of these."""
    for parameters, unit in _parameters((expr.free_symbols | value.free_symbols) - {var}):
        fixed = expr.subs(list(parameters.items()))
        exact = value_at(value, parameters)
        target = number(value.subs(list(parameters.items())))
        if exact is None or target is None or not math.isfinite(target):
            continue
        tolerance = 1e-3 * max(1.0, abs(target))
        for sign in signs(side):
            near = [value_at(fixed, {var: sign * eps * unit}) for eps in _EPSILONS]
            if near[0] is None or near[1] is None:
                continue
            a, b = near[0], near[1]
            if _settled(a, b, exact):
                return True
            if abs(b - target) <= tolerance:
                continue
            if abs(b) > 1e3 * max(1.0, abs(target)) and abs(b) > 2 * abs(a):
                return True
            deep = _window(fixed, var, "+" if sign > 0 else "-", DEEP_SCALE, unit) if exp_depth(expr) < 2 else None
            if deep and max(abs(v - target) for v in deep) > abs(b - target) / 2:
                return True
    return False
