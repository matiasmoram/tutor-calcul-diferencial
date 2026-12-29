"""Signs proved from the shape of an expression in x and y: never negative, or positive everywhere but the origin.

Each function answers True only with a proof; False means "not proved", never "it is false"."""

from collections.abc import Iterable

import sympy as sp

from core.counterexamples.domain.services.deciders.degree import MAX_EXPANDED_DEGREE, expanded_degree
from core.counterexamples.domain.services.deciders.plane import Found, never_zero_off_origin
from core.shared.math.sympy_checks import SYMBOLS

X, Y = SYMBOLS["x"], SYMBOLS["y"]
type Range = tuple[sp.Expr, sp.Expr]

_ZERO, _ONE = sp.Integer(0), sp.Integer(1)
_EVERYTHING: Range = (-sp.oo, sp.oo)
_BOUNDED: dict[type[sp.Basic], Range] = {
    sp.sin: (-_ONE, _ONE),
    sp.cos: (-_ONE, _ONE),
    sp.tanh: (-_ONE, _ONE),
    sp.sign: (-_ONE, _ONE),
    sp.atan: (-sp.pi / 2, sp.pi / 2),
}


def _times(a: sp.Expr, b: sp.Expr) -> sp.Expr:
    return _ZERO if a.is_zero or b.is_zero else a * b


def _smallest(values: Iterable[sp.Expr]) -> sp.Expr:
    return min(values, key=lambda v: sp.N(v, 30))


def _largest(values: Iterable[sp.Expr]) -> sp.Expr:
    return max(values, key=lambda v: sp.N(v, 30))


def value_range(e: sp.Basic) -> Range:
    """An interval that contains every real value of e (not the smallest one)."""
    if e.is_number:
        return (e, e) if isinstance(e, sp.Expr) and e.is_extended_real else _EVERYTHING
    if type(e) in _BOUNDED:
        return _BOUNDED[type(e)]
    if e.is_Symbol:
        return (_ZERO, sp.oo) if e.is_positive else _EVERYTHING
    if isinstance(e, sp.exp):
        lo, hi = value_range(e.args[0])
        return sp.exp(lo), sp.exp(hi)
    if isinstance(e, sp.log):
        lo, hi = value_range(e.args[0])
        return (sp.log(lo) if lo.is_extended_positive else -sp.oo), (sp.log(hi) if hi.is_extended_positive else sp.oo)
    if isinstance(e, sp.Abs):
        lo, hi = value_range(e.args[0])
        return (_ZERO if not (lo.is_positive or hi.is_negative) else _smallest((abs(lo), abs(hi)))), _largest(
            (abs(lo), abs(hi))
        )
    if isinstance(e, (sp.Max, sp.Min)):
        pick = _largest if isinstance(e, sp.Max) else _smallest
        lows, highs = zip(*(value_range(a) for a in e.args), strict=True)
        return pick(lows), pick(highs)
    if isinstance(e, sp.Add):
        ranges = [value_range(a) for a in e.args]
        return sp.Add(*(r[0] for r in ranges)), sp.Add(*(r[1] for r in ranges))
    if isinstance(e, sp.Mul):
        lo, hi = _ONE, _ONE
        for a in e.args:
            c, d = value_range(a)
            ends = [_times(p, q) for p in (lo, hi) for q in (c, d)]
            lo, hi = _smallest(ends), _largest(ends)
        return lo, hi
    if isinstance(e, sp.Pow) and isinstance(e.exp, sp.Rational):
        lo, hi = value_range(e.base)
        if not lo.is_nonnegative:
            return (_ZERO, sp.oo) if e.exp.is_Integer and e.exp.is_even else _EVERYTHING
        if e.exp.is_positive:
            return lo**e.exp, hi**e.exp
        return hi**e.exp, (sp.oo if lo.is_zero else lo**e.exp)
    return _EVERYTHING


def never_negative(e: sp.Basic) -> bool:
    if e.is_nonnegative or value_range(e)[0].is_nonnegative:
        return True
    if isinstance(e, (sp.Add, sp.Mul, sp.Min)):
        return all(never_negative(a) for a in e.args)
    if isinstance(e, sp.Max):
        return any(never_negative(a) for a in e.args)
    return isinstance(e, sp.Pow) and e.exp.is_number and never_negative(e.base)


def positive_off_origin(e: sp.Basic) -> bool:
    """e > 0 at every (x, y) != (0, 0) where it is defined."""
    if e.is_positive or value_range(e)[0].is_positive or isinstance(e, sp.exp):
        return True
    if isinstance(e, sp.Mul):
        return all(positive_off_origin(a) for a in e.args)
    if isinstance(e, sp.Pow) and e.exp.is_number and positive_off_origin(e.base):
        return True
    if isinstance(e, sp.Abs):
        return positive_off_origin(e.args[0]) or positive_off_origin(-e.args[0])
    if isinstance(e, sp.Max) and all(never_negative(a) for a in e.args):
        return positive_off_origin(sp.Add(*e.args))  # type: ignore[arg-type]
    if not isinstance(e, sp.Add):
        return False
    if all(never_negative(a) for a in e.args) and (
        any(positive_off_origin(a) for a in e.args) or _no_common_zero(e.args)
    ):
        return True
    return _positive_quasi_homogeneous(e)


def positive_against_the_worst_case(e: sp.Expr) -> bool:
    """x^2 + y^2 + x y sin(x)/9 > 0 off the origin, because x^2 + y^2 - |x y|/9 is: every bounded factor (a sine, an
    arctangent) is given the value of its range that makes its term smallest."""
    below: list[sp.Expr] = []
    for term in sp.Add.make_args(e):
        bounded = [f for f in sp.Mul.make_args(term) if not f.is_algebraic_expr(X, Y)]
        rest = sp.Mul(*(f for f in sp.Mul.make_args(term) if f not in bounded))
        if not bounded:
            below.append(term)
            continue
        lo, hi = value_range(sp.Mul(*bounded))
        size = _largest((abs(lo), abs(hi)))
        if never_negative(rest) and lo.is_finite:
            below.append(_rational_below(lo) * rest)
        elif size.is_finite:
            below.append(_rational_below(-size) * sp.Abs(rest))
        else:
            return False
    bound = sp.Add(*below)
    return bound.subs({X: 1, Y: 1}).is_positive is True and never_zero_off_origin(bound).holds is True


def _rational_below(v: sp.Expr) -> sp.Expr:
    """`plane` reads rational coefficients: for -pi/2, a rational number a little smaller."""
    return v if v.is_Rational else sp.Rational(sp.floor(1000 * v), 1000)


def common_zero(e: sp.Expr) -> Found:
    """For a sum of terms that are never negative, as |x - y| + sqrt(x^2 + y^4): it is 0 where all of them are."""
    terms = sp.Add.make_args(e)
    if len(terms) < 2 or not all(never_negative(t) for t in terms):
        return Found(None)
    cores = [_core(t) for t in terms]
    found = never_zero_off_origin(sp.Add(*(c**2 for c in cores if c is not None)))
    return found if found.holds or None not in cores else Found(None)


def _core(e: sp.Basic) -> sp.Expr | None:
    """A polynomial that is 0 exactly where e is; None when there is no clear one."""
    if isinstance(e, sp.Abs) or (isinstance(e, sp.Pow) and e.exp.is_number and e.exp.is_positive):
        return _core(e.args[0])
    if isinstance(e, sp.Mul):
        cores = [_core(a) for a in e.args]
        return None if None in cores else sp.Mul(*(c for c in cores if c is not None))
    return e if isinstance(e, sp.Expr) and e.is_polynomial(X, Y) else None


def _zero_only_at(e: sp.Basic, var: sp.Symbol) -> bool:
    """e, built from powers of var, is 0 exactly where var is 0."""
    if e == var:
        return True
    if isinstance(e, sp.Abs):
        return _zero_only_at(e.args[0], var)
    if isinstance(e, sp.Pow):
        return e.exp.is_positive is True and e.exp.is_number and _zero_only_at(e.base, var)
    if isinstance(e, sp.Mul):
        rest = [a for a in e.args if not (a.is_number and a.is_nonzero)]
        return bool(rest) and all(_zero_only_at(a, var) for a in rest)
    return False


def _no_common_zero(terms: Iterable[sp.Basic]) -> bool:
    """The terms are all 0 only at the origin: one of them forces x = 0 and, there, another one forces y = 0 (or the
    other way round). (y - x^2)^2 + x^6 is one."""
    terms = list(terms)
    return any(
        any(_zero_only_at(a, one) for a in terms) and any(_zero_only_at(a.subs(one, 0), other) for a in terms)
        for one, other in ((X, Y), (Y, X))
    )


def _positive_quasi_homogeneous(e: sp.Expr) -> bool:
    """x^2 + xy + y^2, x^4 + x^2 y + y^2: a polynomial whose monomials x^i y^j all have i/n + j/m = 1. Its sign on
    x > 0 and on x < 0 is that of a polynomial in one variable, whose real roots are counted exactly."""
    if expanded_degree(e) > MAX_EXPANDED_DEGREE:
        return False
    try:
        p = sp.Poly(e, X, Y, domain="QQ")
    except (sp.PolynomialError, sp.CoercionFailed, NotImplementedError):
        return False
    n, m = p.degree(0), p.degree(1)
    if not n or not m or any(i * m + j * n != n * m for i, j in p.monoms()):
        return False
    if not all(p.eval((a, b)) > 0 for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))):  # type: ignore[operator]
        return False
    return all(sp.Poly(p.as_expr().subs(X, side), Y).count_roots() == 0 for side in (1, -1))
