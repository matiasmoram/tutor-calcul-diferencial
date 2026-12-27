"""One-variable limits with sympy, cross-checked numerically, and exact comparison of their values."""

import math
from dataclasses import dataclass

import sympy as sp

from core.counterexamples.domain.services.deciders.numeric import number, value_at
from core.counterexamples.domain.values.submission import exp_depth


@dataclass(frozen=True)
class Limit:
    """`exists`: True finite limit, False no finite limit (different side limits, oscillation, infinite), None
    sympy could not tell."""

    exists: bool | None
    value: sp.Expr | None = None


class _DoesNotExist:
    """sympy proved different side limits (still to be confirmed numerically)."""


def _sympy_limit(expr: sp.Expr, var: sp.Symbol, side: str) -> sp.Expr | _DoesNotExist | None:
    """sympy's own answer: an expression, "does not exist", or None when sympy fails."""
    try:
        lim = sp.limit(expr, var, 0, side)
    except ValueError as e:
        # sympy: "The limit does not exist since left hand limit = a and right hand limit = b". Any other
        # ValueError is sympy failing, not a proof.
        return _DoesNotExist() if "does not exist" in str(e) else None
    except Exception:  # NotImplementedError, PoleError, recursion... : sympy cannot tell
        return None
    if not isinstance(lim, sp.Expr) or lim.has(sp.Limit) or lim.has(sp.nan):
        return None
    return lim


def _unbounded_or_oscillating(lim: sp.Expr) -> bool:
    return isinstance(lim, sp.AccumBounds) or lim.has(sp.AccumBounds) or lim.has(sp.oo, -sp.oo, sp.zoo)


def limit(expr: sp.Expr, var: sp.Symbol, side: str = "+-") -> Limit:
    if (exact := _rational_limit(expr, var)) is not None:
        return exact
    if (value := _by_continuity(expr, var)) is not None:
        return Limit(True, sp.simplify(value))
    lim = _sympy_limit(expr, var, side)
    if lim is None:
        return Limit(None)
    if isinstance(lim, _DoesNotExist):
        return Limit(False) if _numerically_unsettled(expr, var, side) else Limit(None)
    if _unbounded_or_oscillating(lim):
        # sympy reads sin(A)^2 + cos(A)^2 with A blowing up as AccumBounds(0, 2): an equivalent form may show the
        # limit. One level of rewrites, each handed straight to sympy (rewriting a rewrite ping-pongs between
        # expand and simplify), and a finite answer only if the numbers do not contradict it: simplify turns
        # sign(h^2)/h into a Piecewise whose sympy limit is 0.
        for form in _rewritten(expr):
            retry = _sympy_limit(form, var, side)
            if isinstance(retry, sp.Expr) and not _unbounded_or_oscillating(retry):
                value = sp.simplify(retry)
                if not _numerically_elsewhere(expr, var, side, value):
                    return Limit(True, value)
        # sympy's "no limit" is a proof only if f visibly keeps oscillating (or jumping, or growing) at every scale.
        return Limit(False, lim) if _numerically_unsettled(expr, var, side) else Limit(None)
    value = sp.simplify(lim)
    if _numerically_elsewhere(expr, var, side, value):
        return Limit(None)
    return Limit(True, value)


MAX_EXPANDED_DEGREE = 130


def expanded_degree(e: sp.Basic) -> int:
    """A bound for the degree of e written as a quotient of polynomials: (x+y+1)^1000 has half a million terms."""
    if isinstance(e, sp.Add):
        return sum(expanded_degree(a) for a in e.args if a.has(sp.Pow) and _divides(a)) + max(
            map(expanded_degree, e.args)
        )
    if isinstance(e, sp.Mul):
        return sum(map(expanded_degree, e.args))
    if isinstance(e, sp.Pow) and isinstance(e.exp, sp.Rational):
        return math.ceil(abs(e.exp) * expanded_degree(e.base))
    return 1 if e.free_symbols else 0


def _divides(e: sp.Basic) -> bool:
    return any(p.exp.is_negative for p in e.atoms(sp.Pow))


def _rational_limit(expr: sp.Expr, var: sp.Symbol) -> Limit | None:
    """The limit of a rational function with rational coefficients (and parameters, taken generic), read from the
    lowest powers of numerator and denominator: exact, and far cheaper than sympy's limit. None if expr is not one."""
    if (
        expr.atoms(sp.NumberSymbol, sp.Float, sp.Function)
        or expr.has(sp.I, sp.zoo, sp.oo, -sp.oo, sp.nan)
        or any(not p.exp.is_Integer for p in expr.atoms(sp.Pow))
        or expanded_degree(expr) > MAX_EXPANDED_DEGREE
    ):
        return None
    try:
        num, den = (sp.Poly(part, var) for part in sp.fraction(sp.cancel(sp.together(expr))))
    except (sp.PolynomialError, NotImplementedError):
        return None
    if num.is_zero:
        return Limit(True, sp.Integer(0))
    (top_power,), top = num.terms()[-1]
    (bottom_power,), bottom = den.terms()[-1]
    if top_power < bottom_power:
        return Limit(False, sp.oo)
    return Limit(True, sp.simplify(top / bottom) if top_power == bottom_power else sp.Integer(0))


_PARAMETER_VALUES = (sp.Rational(3, 7), sp.Rational(-5, 11))


_CONTINUOUS = (sp.Add, sp.Mul, sp.Abs, sp.sin, sp.cos, sp.exp, sp.atan, sp.sinh, sp.cosh, sp.tanh, sp.Max, sp.Min)


def _by_continuity(expr: sp.Expr, var: sp.Symbol) -> sp.Expr | None:
    """The value at var = 0 of an expression continuous there, which is its limit; None when that is not clear. sympy
    gives sign(x) for |x - y|/(|x| + |y|) as y -> 0, which is 1. The other variables are generic, so not 0."""
    generic = {s: sp.Dummy(str(s), real=True, nonzero=True) for s in expr.free_symbols - {var}}

    def continuous(e: sp.Basic) -> bool:
        if e.is_number or e.is_Symbol:
            return True
        if not all(continuous(a) for a in e.args):
            return False
        if isinstance(e, _CONTINUOUS):
            return True
        if isinstance(e, (sp.log, sp.sign)):
            there = e.args[0].subs(var, 0)
            return there.is_positive is True or (isinstance(e, sp.sign) and there.is_nonzero is True)
        if isinstance(e, sp.Pow) and isinstance(e.exp, sp.Rational):
            there = e.base.subs(var, 0)
            return there.is_positive is True or (
                (there.is_nonzero is True or bool(e.exp.is_positive))
                and (e.exp.is_Integer is True or there.is_nonnegative is True)
            )
        return False

    named = expr.subs(list(generic.items()))
    if not continuous(named):
        return None
    value = named.subs(var, 0).subs([(d, s) for s, d in generic.items()])
    return value if isinstance(value, sp.Expr) and not value.has(sp.nan, sp.zoo, sp.oo, -sp.oo) else None


def _rewritten(expr: sp.Expr) -> list[sp.Expr]:
    """Equivalent forms on which sympy's limit may succeed where it reported AccumBounds on the original. A form with
    a Piecewise is dropped: sympy takes the limit of one branch and may pick the one valid only at 0."""
    out: list[sp.Expr] = []
    for rewrite in (sp.expand, sp.trigsimp, sp.simplify):
        try:
            form = rewrite(expr)
        except Exception:
            continue
        if isinstance(form, sp.Expr) and form != expr and form not in out and not form.has(sp.Piecewise):
            out.append(form)
    return out


def _signs(side: str) -> tuple[int, ...]:
    return {"+": (1,), "-": (-1,)}.get(side, (1, -1))


_WINDOW = tuple(sp.Rational(w, 100) for w in (100, 121, 143, 167, 194))
_SCALES = tuple(sp.Rational(1, 10**k) for k in (3, 6, 9, 12))
# Far below any float: t^(1/100) or 1/sqrt(log t) still look constant at 1e-12, and here they do not. sin(1/t^2)
# needs 2000 digits to be evaluated.
_DEEP_SCALE = sp.Rational(1, 10**1000)
_DEEP_DIGITS = 12000


def _window(expr: sp.Expr, var: sp.Symbol, side: str, scale: sp.Expr) -> list[sp.Float] | None:
    """f across [scale, 2 scale], on the sides asked for; None if it is not real at some point."""
    digits = _DEEP_DIGITS if scale == _DEEP_SCALE else 400
    values = [value_at(expr, {var: sign * w * scale}, digits) for sign in _signs(side) for w in _WINDOW]
    return None if None in values else [v for v in values if v is not None]


def _numerically_unsettled(expr: sp.Expr, var: sp.Symbol, side: str) -> bool:
    """f near 0 keeps a spread that does not shrink: across the window [s, 2s] (both sides when two-sided) the values
    differ at every scale s, and as much at the smallest scale as at the largest. A jump, an oscillation like
    sin(1/t) and a blow-up all qualify; a slow convergence, or an identity sympy did not see, does not."""
    params = sorted(expr.free_symbols - {var}, key=str)
    # exp(exp(1/t)) has no value that fits in memory at the deep scale.
    scales = (*_SCALES, _DEEP_SCALE) if exp_depth(expr) < 2 else _SCALES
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


def _numerically_elsewhere(expr: sp.Expr, var: sp.Symbol, side: str, value: sp.Expr) -> bool:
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
        for sign in _signs(side):
            near = [value_at(fixed, {var: sign * eps}) for eps in _EPSILONS]
            if near[0] is None or near[1] is None:
                continue
            a, b = near[0], near[1]
            if abs(b - target) <= tolerance:
                continue
            if _settled(a, b) or (abs(b) > 1e3 * max(1.0, abs(target)) and abs(b) > 2 * abs(a)):
                return True
            deep = _window(fixed, var, "+" if sign > 0 else "-", _DEEP_SCALE) if exp_depth(expr) < 2 else None
            if deep and max(abs(v - target) for v in deep) > abs(b - target) / 2:
                return True
    return False


def compare(a: sp.Expr, b: sp.Expr) -> bool | None:
    """True only when sympy simplifies a - b to 0; False when a - b is clearly nonzero at an exact sample point
    (60 digits, so a perturbation of 1e-15 is seen); None otherwise. No numeric tolerance can make "equal" true."""
    try:
        d = sp.simplify(a - b)
    except Exception:
        return None
    if d == 0:
        return True
    params = sorted(d.free_symbols, key=str)
    for values in _COMPARE_POINTS:
        try:
            v = complex(sp.N(d.subs(dict(zip(params, values, strict=False))), 60))
        except (TypeError, ValueError, ZeroDivisionError):
            continue
        if math.isfinite(abs(v)) and abs(v) > 1e-40:
            return False
    return None


_COMPARE_POINTS = tuple(
    tuple(sp.Rational(n, d) for n, d in row)
    for row in (((3, 7), (-5, 11), (2, 13)), ((-17, 19), (7, 3), (-1, 5)), ((11, 2), (1, 9), (13, 6)))
)
