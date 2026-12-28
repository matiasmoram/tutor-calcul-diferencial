"""Where a feature thinner than any grid can hide: near the curves on which a part of f is 0.

exp(-(y-x-x^2)^2/(x^2+y^2)^20) is 1 on y = x + x^2 and 0 at any other point a grid would try. The parts looked at are the
sums inside f, the factors of the polynomial ones, and the differences between the arguments of a maximum. A part of first
degree in x or in y gives its curve exactly; any other polynomial gives points of it, to hundreds of digits."""

from collections.abc import Iterator
from itertools import combinations

import sympy as sp

from core.counterexamples.domain.services.deciders.context import T, Undecided, X, Y, at
from core.counterexamples.domain.services.deciders.degree import expanded_degree
from core.counterexamples.domain.services.deciders.one_variable import limit
from core.shared.math.roots import real_roots, to_rational

type Pair = tuple[sp.Expr, sp.Expr]

_MAX_DEGREE = 24
_MAX_PARTS = 12
_DISTANCES = (sp.Rational(1, 10**3), sp.Rational(1, 10**12), sp.Rational(1, 10**18))
# How far from the curve, for a point at distance d from the origin: u r^20/(u^2 + r^40) is 0 on u = 0 and highest at
# u = r^20.
_HEIGHTS = tuple((c, k) for k in range(1, 41) for c in (1, -1, 30, -30))


def zero_curves(expr: sp.Expr) -> list[Pair]:
    """The curves (x(t), y(t)) -> (0, 0), t -> 0+, on which a part of expr is 0."""
    curves = [curve for part in _parts(expr)[:_MAX_PARTS] for curve in _solved(part)]
    return [c for c in dict.fromkeys(curves) if all(limit(v, T, "+").value == 0 for v in c)]


def ridges(expr: sp.Expr) -> Iterator[list[list[Pair]]]:
    """For each part of expr, points on the curves where it is 0 and close to them, at each distance from the origin.
    Undecided when there are too many parts to look at."""
    parts = _parts(expr)
    if len(parts) > _MAX_PARTS:
        raise Undecided(
            f"La funció té més de {_MAX_PARTS} parts que s'anul·len a l'origen, i el verificador no pot mirar a prop de totes. "
            "Busca una funció més simple."
        )
    for part in parts:
        yield [
            [(x, y + offset) for x, y in _points(part, d) for offset in (0, *(c * d**k for c, k in _HEIGHTS))]
            for d in _DISTANCES
        ]


def _parts(expr: sp.Expr) -> list[sp.Expr]:
    """The parts of expr in both variables that are 0 at the origin."""
    found: dict[sp.Expr, None] = {}
    for node in sp.preorder_traversal(expr):
        if isinstance(node, sp.Add):
            found.update(dict.fromkeys(_factors(node)))
        elif isinstance(node, (sp.Max, sp.Min)):
            for a, b in combinations(node.args, 2):
                found.update(dict.fromkeys(_factors(a - b)))  # type: ignore[operator]
    return [u for u in found if u.free_symbols == {X, Y} and at(u, 0, 0).is_zero]


def _factors(e: sp.Expr) -> list[sp.Expr]:
    if not e.is_rational_function(X, Y) or expanded_degree(e) > _MAX_DEGREE:
        return [e]
    try:
        numerator = sp.fraction(sp.together(e))[0]
        return [f.as_expr() for f, _ in sp.Poly(numerator, X, Y, domain="QQ").factor_list()[1]]
    except (sp.PolynomialError, sp.CoercionFailed, NotImplementedError):
        return [e]


def _solved(part: sp.Expr) -> Iterator[Pair]:
    for free, fixed in ((Y, X), (X, Y)):
        slope = sp.diff(part, free)
        if slope.has(free) or slope.is_zero:
            continue
        for side in (T, -T):
            value = sp.cancel((-part.subs(free, 0) / slope).subs(fixed, side))
            yield (side, value) if free == Y else (value, side)


def _points(part: sp.Expr, distance: sp.Expr) -> Iterator[Pair]:
    curves = list(_solved(part))
    if curves:
        yield from ((to_rational(x.subs(T, distance)), to_rational(y.subs(T, distance))) for x, y in curves)
        return
    if not part.is_polynomial(X, Y) or expanded_degree(part) > _MAX_DEGREE:
        return
    for free, fixed in ((Y, X), (X, Y)):
        for side in (distance, -distance):
            for root in real_roots(part.subs(fixed, side), free):
                if abs(root) < 1:
                    yield (side, root) if free == Y else (root, side)
