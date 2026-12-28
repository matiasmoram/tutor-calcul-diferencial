"""The lines and directions where f may behave differently from a generic one: the special slopes of f along
y = m x, and the directions in which the submission's paths leave the origin."""

from itertools import pairwise, starmap

import sympy as sp

from core.counterexamples.domain.services.deciders.context import Ctx, H, M, T, at
from core.counterexamples.domain.services.deciders.degree import MAX_EXPANDED_DEGREE, expanded_degree
from core.counterexamples.domain.services.deciders.one_variable import Limit, limit
from core.counterexamples.domain.services.deciders.paths import readable_paths
from core.counterexamples.domain.services.deciders.sampling import DIRECTIONS, PROBE_DIRECTIONS
from core.counterexamples.domain.services.deciders.signs import never_negative


def special_directions(ctx: Ctx) -> tuple[list[tuple[sp.Expr, sp.Expr]], bool]:
    """The usual directions, the directions (1, m) of `slopes_to_try`, and the direction in which each path of
    the submission leaves the origin (a feature along a line the student singled out is where to look). False when the
    special directions could not all be found."""
    slopes, complete = slopes_to_try(at(ctx.g, H, M * H))
    out: list[tuple[sp.Expr, sp.Expr]] = [(sp.Integer(u), sp.Integer(w)) for u, w in DIRECTIONS]
    out += [(sp.Integer(1), m) for m in slopes]
    out += path_directions(ctx)
    return list(dict.fromkeys(out)), complete


def probe_directions() -> list[tuple[sp.Expr, sp.Expr]]:
    """One every 7.5 degrees: what is left to try when the special directions, or a generic one, cannot be computed."""
    return [(sp.Integer(u), sp.Integer(w)) for u, w in PROBE_DIRECTIONS]


def path_directions(ctx: Ctx) -> list[tuple[sp.Expr, sp.Expr]]:
    """The direction in which each path of the submission leaves the origin."""
    out: list[tuple[sp.Expr, sp.Expr]] = []
    for px, py in readable_paths(ctx):
        slope = limit(py / px, T, "+") if px != 0 else Limit(None)
        if slope.exists and slope.value is not None and slope.value.is_real:
            x_sign = limit(sp.sign(px), T, "+").value or sp.Integer(1)
            out.append((x_sign, x_sign * slope.value))
        elif px == 0 or (limit(px / py, T, "+").value == 0 if py != 0 else False):
            out.append((sp.Integer(0), limit(sp.sign(py), T, "+").value or sp.Integer(1)))
    return out


def path_slopes(ctx: Ctx) -> list[sp.Expr]:
    """Slopes of the lines tangent to the submission's paths: a line the student singled out is worth checking."""
    return [w / u for u, w in path_directions(ctx) if u != 0]


_MAX_SPECIAL = 12


def slopes_to_try(on_line: sp.Expr) -> tuple[list[sp.Expr], bool]:
    """The special slopes and one in each sector between them, where |(y-2x)(y-3x)| has one formula; True when the special
    ones are all there."""
    special, complete = _special_slopes(on_line)
    if not special:
        return [], complete
    # The sectors first: their limits are easier for sympy, and one of them is often enough to refute the property.
    return [special[0] - 1, *starmap(_between, pairwise(special)), special[-1] + 1, *special], complete


def _between(low: sp.Expr, high: sp.Expr) -> sp.Expr:
    """A rational number between them, with few digits."""
    a, b = sp.N(low, 60), sp.N(high, 60)
    unit = sp.Integer(10) ** max(0, 1 - sp.floor(sp.log(b - a, 10)))
    return sp.floor((a + b) / 2 * unit) / unit


def _special_slopes(on_line: sp.Expr) -> tuple[list[sp.Expr], bool]:
    """The real slopes m where f(h, m h) can behave differently from a generic m, and True when these are all of them.

    Away from them, every part of f that matters for the limit has the leading term in h of a generic m. They are the
    real roots of the coefficients (polynomials in m) of the rational functions of h that f is built from, and of the
    first Taylor term of its analytic sums, such as sin(m h) - 2 h. A part that matters is a denominator, or whatever is
    inside a function, an absolute value or a root; a numerator that vanishes for some m only makes f smaller. Where the
    leading term cannot be read (sin(m), a sum with |h|^(1/2)), the answer is not complete."""
    roots: set[sp.Expr] = set()

    def visit(e: sp.Basic, matters: bool) -> bool:
        """Adds the special slopes of e; False when some may be missing."""
        if not e.has(M):
            return True
        if expanded_degree(e) <= MAX_EXPANDED_DEGREE and (found := _coefficient_roots(e)) is not None:
            roots.update(found)
            return True
        if isinstance(e, sp.Add) and (found := _taylor_roots(e)) is not None:
            roots.update(found)
            return True
        if isinstance(e, sp.Pow) and not e.exp.has(M):
            return visit(e.base, matters or not (e.exp.is_Integer and e.exp.is_positive))
        if isinstance(e, sp.Mul):
            return all([visit(a, matters) for a in e.args])
        if isinstance(e, sp.Add):
            # The leading terms of the summands can cancel: h sin(1/h) - m h. Not when none is negative;
            # and, outside a denominator, not when each summand has its own finite limit.
            found_all = all([visit(a, matters) for a in e.args])
            alone = all(never_negative(a) for a in e.args)
            return found_all and (alone or (not matters and all(limit(a, H).exists for a in e.args)))
        if isinstance(e, sp.exp):  # never 0
            return visit(e.args[0], True)
        if isinstance(e, sp.Abs):
            return visit(e.args[0], True)
        if isinstance(e, (sp.Max, sp.Min)) and len(e.args) == 2:  # max(a, b) = (a + b + |a - b|)/2
            return visit(e.rewrite(sp.Abs), matters)
        if isinstance(e, sp.floor):
            # It jumps where its argument reaches an integer: for the slopes near a value that moves with m, anywhere.
            settled = limit(e.args[0], H).value
            return settled is not None and not settled.has(M) and visit(e.args[0] - sp.floor(settled), True)
        if isinstance(e, sp.sign) or (isinstance(e, sp.Function) and e.has(H)):
            # In a denominator, sin(u) is 0 where u is a multiple of pi: u(m) must not settle on a value that moves.
            found_all = all([visit(a, True) for a in e.args])
            return found_all and (not matters or isinstance(e, sp.sign) or _settles_on_zero(e.args))
        return False  # sin(m), h**m...: zeros or singular values in m that no coefficient shows

    try:
        complete = visit(on_line, False)
    except _RootsUnknown:
        complete = False
    if len(roots) > _MAX_SPECIAL:
        return [], False
    return sorted(roots, key=lambda r: sp.N(r, 60)), complete


def generic_limit(expr: sp.Expr) -> Limit:
    """The limit in h of an expression with the direction left as a parameter. Not tried when a floor(u) has a u that
    tends to a different value for each direction: sympy can take minutes, and the answer would change at every integer."""
    for u in (f.args[0] for f in expr.atoms(sp.floor) if f.free_symbols - {H}):
        settled = limit(u, H)
        if settled.exists is None or (settled.value is not None and settled.value.free_symbols):
            return Limit(None)
    return limit(expr, H)


def _settles_on_zero(args: tuple[sp.Basic, ...]) -> bool:
    return all(isinstance(a, sp.Expr) and limit(a, H).value == 0 for a in args)


class _RootsUnknown(Exception):
    """A polynomial in m whose real roots cannot all be written down."""


def _coefficient_roots(e: sp.Basic) -> set[sp.Expr] | None:
    """The real roots in m of the coefficients of the numerator and denominator of e, when e is a rational function
    of h whose coefficients are polynomials in m; None otherwise. Raises _RootsUnknown when some may be missing."""
    try:
        num, den = sp.fraction(sp.cancel(sp.together(e)))
        coefficients = [c for part in (num, den) for c in sp.Poly(part, H).coeffs()]
    except (sp.PolynomialError, sp.GeneratorsNeeded, NotImplementedError, TypeError, ValueError):
        return None
    if not all(c.is_polynomial(M) for c in coefficients):
        return None
    return {root for c in coefficients if c.has(M) for root in _real_roots(sp.Poly(c, M))}


def _real_roots(p: sp.Poly) -> list[sp.Expr]:
    """All of them, isolated exactly. The three real roots of m^3 - 3m + 1 have complex numbers in their radicals, so the
    formulas of `sp.solve` do not show that they are real."""
    if p.domain.is_ZZ or p.domain.is_QQ:
        return [root for root, _ in p.real_roots(multiple=False)]
    if p.degree() > 2:
        raise _RootsUnknown
    roots = sp.solve(p.as_expr(), M)
    if any(root.is_real is None for root in roots):
        raise _RootsUnknown
    return [root for root in roots if root.is_real]


_ANALYTIC = (sp.Add, sp.Mul, sp.exp, sp.sin, sp.cos, sp.sinh, sp.cosh, sp.tanh, sp.atan)
_MAX_TAYLOR = 6


def _taylor_roots(e: sp.Expr) -> set[sp.Expr] | None:
    """The real roots in m of the first Taylor coefficient in h of e; None when e is not analytic in h, or that coefficient
    is not found or not a polynomial. For any other m, e has that leading term."""
    if not all(
        isinstance(node, _ANALYTIC)
        or node.is_Atom
        or (isinstance(node, sp.Pow) and node.exp.is_Integer and node.exp > 0)
        for node in sp.preorder_traversal(e)
    ):
        return None
    derivative = e
    for _ in range(_MAX_TAYLOR):
        coefficient = sp.expand(derivative.subs(H, 0))
        if sp.simplify(coefficient) != 0:
            return set(_real_roots(sp.Poly(coefficient, M))) if coefficient.is_polynomial(M) else None
        derivative = sp.diff(derivative, H)
    return None
