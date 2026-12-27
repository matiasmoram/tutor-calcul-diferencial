"""Where a polynomial in x and y is 0, or negative, over the whole plane: decided exactly, however far from the origin.

A squarefree p(x, y) changes the number of its real roots in y only at the real roots of D(x) = lc_y(p) disc_y(p). One
rational x in each interval between them, and one rational y between the real roots of p(x, .), reach every region of the
plane where p is not 0. What is left are points without a curve, as (2, 3) for (x-2)^2 + (y-3)^2: there both partial
derivatives are 0, so x is a root of D and y one of the same polynomial with x and y exchanged."""

# sympy's stubs are too imprecise for polynomials (generators typed as int, intervals as numbers): the same reason why
# core/shared/math is left out in pyproject.toml. Names, imports and calls are still checked.
# pyright: reportArgumentType=false, reportIndexIssue=false, reportOperatorIssue=false, reportAttributeAccessIssue=false

from collections.abc import Callable, Iterator
from itertools import pairwise
from typing import NamedTuple

import sympy as sp

from core.counterexamples.domain.services.deciders.one_variable import expanded_degree
from core.shared.math.sympy_checks import SYMBOLS

X, Y = SYMBOLS["x"], SYMBOLS["y"]
_A, _B = sp.symbols("a b", positive=True)

# The discriminant has degree about n^2 in the total degree n, with huge coefficients: x^12 and y^12 take a second,
# x^16 and y^16 forty.
_MAX_DEGREE, _MAX_DEGREES_MULTIPLIED = 16, 150
_MAX_CANDIDATES = 400
_DIGITS = 60
# At candidates known to _DIGITS digits, relative to the size of the terms: below the first the value is 0, above the
# second it is not, and between them nobody knows.
_IS_ZERO, _NOT_ZERO = sp.Float("1e-50"), sp.Float("1e-40")

type Point = tuple[sp.Expr, sp.Expr]


class Found(NamedTuple):
    """`holds`: True proved on the whole plane, False refuted at `where`, None not decided."""

    holds: bool | None
    where: Point | None = None


_OPEN = Found(None)


def never_zero_off_origin(e: sp.Expr) -> Found:
    """Whether e != 0 at every (x, y) != (0, 0)."""
    return _on_every_piece(_quotient(e)[0], _zero_off_origin)


def nowhere_negative(e: sp.Expr) -> Found:
    """Whether e >= 0 at every (x, y)."""
    numerator, denominator = _quotient(e)
    return _on_every_piece(numerator * denominator, _negative_somewhere)


def _quotient(e: sp.Expr) -> tuple[sp.Expr, sp.Expr]:
    """Numerator and denominator: the denominator has its own condition, that it is not 0."""
    if e.is_rational_function(X, Y) and not e.is_polynomial(X, Y) and expanded_degree(e) <= _MAX_DEGREE:
        return sp.fraction(sp.together(e))
    return e, sp.Integer(1)


def _on_every_piece(e: sp.Expr, decide: Callable[[sp.Poly], Found]) -> Found:
    try:
        pieces = list(_pieces(e))
        if not pieces:
            return _OPEN
        answer = Found(True)
        for poly, back in pieces:
            found = decide(poly)
            if found.holds is False and found.where is not None:
                return Found(False, back(found.where))
            if found.holds is None:
                answer = _OPEN
        return answer
    except (sp.PolynomialError, sp.CoercionFailed, NotImplementedError, sp.polys.polyerrors.DomainError):
        return _OPEN


def _pieces(e: sp.Expr) -> Iterator[tuple[sp.Poly, Callable[[Point], Point]]]:
    """e as one polynomial, or, when it has |x|, |y| or their roots, as one for each quadrant: x = s a^(2q)
    makes |x|^(1/q) = a^2. It is read for a, b > 0; with only even powers of a and b, that is every a and b."""
    if e.is_polynomial(X, Y):
        yield _poly(e, X, Y), lambda p: p
        return
    q = {X: 1, Y: 1}
    for power in e.atoms(sp.Pow):
        if isinstance(power.exp, sp.Rational):
            for v in q:
                if power.base.has(v):
                    q[v] = int(sp.ilcm(q[v], power.exp.q))
    n, m = 2 * q[X], 2 * q[Y]
    for s in (1, -1):
        for t in (1, -1):
            piece = e.xreplace({sp.sign(X): sp.Integer(s), sp.sign(Y): sp.Integer(t)})
            piece = sp.powdenest(piece.subs([(X, s * _A**n), (Y, t * _B**m)], simultaneous=True))
            if not piece.is_polynomial(_A, _B) or not _same_on_the_axes(e, piece, n, m, s, t):
                raise sp.PolynomialError("not a polynomial on each quadrant")
            poly = _poly(piece, _A, _B)
            if any(i % 2 or j % 2 for i, j in poly.monoms()):
                raise sp.PolynomialError("not the same for a and -a")
            yield poly, lambda p, s=s, t=t: (s * p[0] ** n, t * p[1] ** m)


def _same_on_the_axes(e: sp.Expr, piece: sp.Expr, n: int, m: int, s: int, t: int) -> bool:
    """sign(x) was read as s, which it is not at x = 0: that only matters where it is not multiplied by 0."""
    if not e.has(sp.sign):
        return True
    root_a, root_b = _A**n * s, _B**m * t
    on_y = e.subs(X, 0).subs(Y, root_b) - piece.subs(_A, 0)
    on_x = e.subs(Y, 0).subs(X, root_a) - piece.subs(_B, 0)
    values = [d.subs(v, sp.Rational(k, 3)) for d, v in ((on_y, _B), (on_x, _A)) for k in range(1, 12)]
    return all(sp.simplify(v) == 0 for v in values)


def _poly(e: sp.Expr, x: sp.Symbol, y: sp.Symbol) -> sp.Poly:
    if expanded_degree(e) > _MAX_DEGREE:
        raise sp.PolynomialError("too big")
    # Only rational coefficients: with 1.41421356 for sqrt(2), x^2 - 2 sqrt(2) x y + 2 y^2 would lose its line of zeros.
    p = sp.Poly(e, x, y, domain="QQ")
    if p.degree(x) * p.degree(y) > _MAX_DEGREES_MULTIPLIED:
        raise sp.PolynomialError("too big")
    return p


def _zero_off_origin(p: sp.Poly) -> Found:
    answer = Found(True)
    if p.is_zero:
        return Found(False, (sp.Integer(1), sp.Integer(1)))
    for factor, _ in p.factor_list()[1]:
        found = _factor_zero(factor)
        if found.holds is False:
            return found
        if found.holds is None:
            answer = _OPEN
    return answer


def _factor_zero(q: sp.Poly) -> Found:
    """The same for q irreducible."""
    x, y = q.gens
    for var, other in ((x, y), (y, x)):
        if q.degree(other) == 0:
            # A root is a whole line, and a line has points other than the origin.
            roots = _roots(sp.Poly(q.as_expr(), var, domain="QQ"))
            if not roots:
                return Found(True)
            return Found(False, (roots[0], sp.Integer(1)) if var == x else (sp.Integer(1), roots[0]))
    separating = _critical(q, x, y)
    for x0 in _between(separating, avoid_zero=True):
        roots = _roots(sp.Poly(q.as_expr().subs(x, x0), y, domain="QQ"))
        if roots:
            return Found(False, (x0, roots[0]))
    xs, ys = _roots(separating), _roots(_critical(q, y, x))
    if len(xs) * len(ys) > _MAX_CANDIDATES:
        return _OPEN
    for a in xs:
        for b in ys:
            if a == 0 and b == 0:
                continue
            terms = [c * a**i * b**j for (i, j), c in q.terms()]
            value, size = abs(sum(terms)), sum(abs(v) for v in terms)
            if value <= _IS_ZERO * size:
                return Found(False, (a, b))
            if value <= _NOT_ZERO * size:
                return _OPEN
    return Found(True)


def _negative_somewhere(p: sp.Poly) -> Found:
    if p.is_zero:
        return Found(True)
    x, y = p.gens
    q = p.sqf_part()
    if q.degree(y) == 0:
        q = q * sp.Poly(y, x, y)  # every x interval, any y
    for x0 in _between(_critical(q, x, y), avoid_zero=False):
        line = sp.Poly(p.as_expr().subs(x, x0), y, domain="QQ")
        for y0 in _between(line, avoid_zero=False):
            if line.eval(y0) < 0:
                return Found(False, (x0, y0))
    return Found(True)


def _critical(q: sp.Poly, x: sp.Symbol, y: sp.Symbol) -> sp.Poly:
    """D(x), whose real roots separate the x where q(x, .) has the same number of real roots."""
    lead = sp.Poly(q.as_expr(), y).LC()
    if q.degree(y) <= 1:
        # No discriminant: q = lead y + rest, and where lead is 0 nothing is left but rest.
        return sp.Poly(lead, x, domain="QQ").sqf_part()
    d = sp.Poly(sp.expand(lead * sp.discriminant(q.as_expr(), y)), x, domain="QQ")
    if d.is_zero:
        raise sp.PolynomialError("not squarefree")
    return d.sqf_part()


def _roots(p: sp.Poly) -> list[sp.Expr]:
    return [] if p.degree() <= 0 else [_refined(r) for r in p.sqf_part().real_roots()]


def _refined(root: sp.Expr) -> sp.Expr:
    return root if root.is_Rational else root.evalf(_DIGITS)


def _between(p: sp.Poly, avoid_zero: bool) -> list[sp.Rational]:
    """One rational number in each open interval that the real roots of p leave."""
    ends = [] if p.degree() <= 0 else [i for i, _ in p.sqf_part().intervals()]
    if not ends:
        return [sp.Integer(1)]
    eps = sp.Rational(1, 10**6)
    # Isolating intervals may share an end, which can only be a root of p when the interval is that point.
    while any(b[0] <= a[1] for a, b in pairwise(ends)):
        eps /= 10**6
        ends = [i for i, _ in p.sqf_part().intervals(eps=eps)]
    out = [ends[0][0] - 1, *((a[1] + b[0]) / 2 for a, b in pairwise(ends)), ends[-1][1] + 1]
    if avoid_zero and 0 in out:
        k = out.index(sp.Integer(0))
        right = ends[k][0] if k < len(ends) else sp.Integer(1)
        out[k] = right / 2 if right != 0 else -sp.Rational(1, 2)
    return out
