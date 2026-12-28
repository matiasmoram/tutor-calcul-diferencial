"""A radial bound G(r): G -> 0 is checked exactly, the inequality on a grid of points ("plausible")."""

import math
import random
import zlib
from collections.abc import Callable, Iterator
from operator import itemgetter

import sympy as sp

from core.counterexamples.domain.services.deciders.context import (
    THETA,
    Ctx,
    H,
    M,
    R,
    T,
    Undecided,
    X,
    Y,
    at,
    describe,
    parse_expression,
    tex,
)
from core.counterexamples.domain.services.deciders.degree import MAX_EXPANDED_DEGREE, expanded_degree
from core.counterexamples.domain.services.deciders.directions import probe_directions, slopes_to_try
from core.counterexamples.domain.services.deciders.numeric import (
    distance_to_origin,
    float_function,
    long_function,
    real,
    safe,
    value_at,
)
from core.counterexamples.domain.services.deciders.one_variable import compare, limit
from core.counterexamples.domain.services.deciders.paths import readable_paths
from core.counterexamples.domain.services.deciders.ridges import ridges, zero_curves
from core.counterexamples.domain.services.deciders.sampling import DIRECTIONS, HUG_POWERS, SWEEP_ANGLES, SWEEP_RADII
from core.counterexamples.domain.services.deciders.wording import decimal, shown_point
from core.counterexamples.domain.values.submission import exp_depth
from core.counterexamples.domain.values.verdict import VerdictStatus
from core.shared.math.roots import ROOT_DIGITS, real_roots

R_MAX = 0.5
_RADII = tuple(R_MAX * 10 ** (-k / 3) * f for k in range(43) for f in (1.0, 0.977))  # down to ~1e-14
_ANGLES = tuple(2 * math.pi * j / 120 for j in range(120)) + tuple(2 * math.pi * j / 120 + 0.0123 for j in range(120))
_MAX_EXACT = 200  # points looked at with exact values, a millisecond each
_MIN_EVALUATED = 0.5  # of the grid points; fewer (f undefined almost everywhere?) and the bound is not judged


def bound(ctx: Ctx, expr: sp.Expr, target: sp.Expr, what: str) -> tuple[VerdictStatus, str]:
    """|expr - target| <= G(r) near the origin, with G the student's bound: G -> 0 exactly, the inequality sampled."""
    if not ctx.cert.bound.strip():
        raise Undecided(f"Falta la fita $G(r)$ per a {what}.")
    G = parse_expression(ctx.cert.bound, {"r"}, "La fita")
    ctx.log(f"G(r) = {sp.latex(G)}")
    lim = limit(G, R, "+")
    if lim.exists is None:
        raise Undecided("El verificador no pot calcular el límit de $G(r)$ quan $r\\to0^+$.")
    if lim.exists is False or lim.value is None or compare(lim.value, sp.Integer(0)) is not True:
        return (
            "indeterminat",
            f"$G(r)$ no tendeix a 0 quan $r\\to0^+$ (tendeix a ${describe(lim)}$): no és una fita útil.",
        )
    # Exact first: along fixed rays, the curves where a part of expr is 0 and every path of the submission, expr must tend
    # to target. A bound can only be sampled, and a feature thinner than the grid (a spike on a line, a change below the
    # smallest radius) slips by.
    if (refuted := _refuted_on_curves(ctx, expr - target)) is not None:
        return "falla", refuted
    polar = sp.Abs(at(expr - target, R * sp.cos(THETA), R * sp.sin(THETA)))
    try:
        f_num, g_num = float_function(polar, (R, THETA)), float_function(G, (R,))
    except Exception as e:
        raise Undecided(f"No s'ha pogut avaluar numèricament ({type(e).__name__}).") from e
    rng = random.Random(zlib.crc32(f"{expr}|{G}".encode()))  # reproducible per submission
    scattered = [(R_MAX * 10 ** (-12 * rng.random()), 2 * math.pi * rng.random()) for _ in range(600)]
    grid = [
        (r, theta)
        for r in _RADII
        # The angles of the grid, plus angles that hug the axes as r shrinks (curves like y = x^2, y^2 = x^3).
        for theta in (
            *_ANGLES,
            *(b + s * r**p for b in (0.0, math.pi / 2, math.pi, 3 * math.pi / 2) for s in (1, -1) for p in HUG_POWERS),
        )
    ]
    # A fine angular sweep at a few radii: a feature narrow in angle (a spike along a line) is only seen this way.
    sweep = [(r, theta) for r in SWEEP_RADII for theta in SWEEP_ANGLES]
    exceeded = _exceeded_message(expr - target, G)
    if (message := _exceeded_on_a_ridge(expr - target, exceeded)) is not None:
        return "indeterminat", message
    for x, y in _extreme_points(expr - target):
        if (message := exceeded(x, y)) is not None:
            return "indeterminat", message
    evaluated = total = 0
    unreadable: list[tuple[float, float]] = []
    suspects: list[tuple[float, float]] = []
    for r, theta in (*grid, *sweep, *scattered):
        total += 1
        g_val = real(safe(g_num, r))
        e_val = real(safe(f_num, r, theta))
        if e_val is None or g_val is None or not math.isfinite(g_val):
            unreadable.append((r, theta))
            continue
        evaluated += 1
        if e_val > g_val * (1 + 1e-9) + 1e-12:
            suspects.append((r, theta))
    # Floats only find the candidates: (e^x cos y - 1 - x)/r loses every digit to cancellation near the origin. The points
    # farthest from it, where floats are most reliable, and a sample of the rest.
    suspects.sort(reverse=True)
    for r, theta in dict.fromkeys([*suspects[:_MAX_EXACT], *_sample(suspects)]):
        if (message := exceeded(*_exact_point(r, theta))) is not None:
            return "indeterminat", message
    if evaluated < _MIN_EVALUATED * total:
        # x^60/(x^60+y^60) is 0/0 in floats near the origin: a sample of those points, with exact values.
        for r, theta in (sample := _sample(unreadable)):
            x, y = _exact_point(r, theta)
            if (message := exceeded(x, y)) is not None:
                return "indeterminat", message
            if value_at(expr - target, {X: x, Y: y}) is None or value_at(G, {R: distance_to_origin(x, y)}) is None:
                raise Undecided("No s'ha pogut avaluar la funció en prou punts per comprovar la fita.")
        evaluated += len(sample)
    return "plausible", (
        f"$G(r)\\to0$ i la fita es compleix en els {evaluated} punts provats amb $0<r\\le{decimal(R_MAX)}$ "
        "(comprovació numèrica, no una demostració)."
    )


def _sample(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return points[:: max(1, math.ceil(len(points) / _MAX_EXACT))]


def _exact_point(r: float, theta: float) -> tuple[sp.Expr, sp.Expr]:
    return sp.Rational(r * math.cos(theta)), sp.Rational(r * math.sin(theta))


def _exceeded_message(expr: sp.Expr, G: sp.Expr) -> Callable[[sp.Expr, sp.Expr], str | None]:
    """What to tell the student when |expr| > G(r) at an exact point; None when the bound holds there."""

    def check(x: sp.Expr, y: sp.Expr) -> str | None:
        value, radius = value_at(expr, {X: x, Y: y}), distance_to_origin(x, y)
        allowed = value_at(G, {R: radius})
        if value is None or allowed is None or abs(value) <= allowed * (1 + sp.Float("1e-20")):
            return None
        return (
            f"La fita no es compleix: a $(x,y)\\approx{shown_point(x, y)}$ ($r\\approx{decimal(radius)}$) el valor és "
            f"${decimal(abs(value))}$ i $G(r)\\approx{decimal(allowed)}$. Busca una fita més gran, o revisa si la propietat és "
            "certa."
        )

    return check


_EXTREME_DISTANCES = tuple(sp.Rational(1, 10**k) for k in (3, 8, 40))
MAX_EXTREME_DEGREE = 40
_DECREASES = sp.Rational(9, 10)  # t^(1/50) from one distance of the ridges to the next


def _exceeded_on_a_ridge(expr: sp.Expr, exceeded: Callable[[sp.Expr, sp.Expr], str | None]) -> str | None:
    f = long_function(expr, (X, Y), ROOT_DIGITS)
    for points_at_each_distance in ridges(expr):
        if not all(points_at_each_distance):
            continue
        tops = [max(((abs(f(*p) or 0), p) for p in points), key=itemgetter(0)) for points in points_at_each_distance]
        for _, (x, y) in tops:
            if (message := exceeded(x, y)) is not None:
                return message
        # G may be so slow that every point fits below it: 2 r^(1/100) is still 1.5 at r = 1e-12.
        (high_near, _), (high_nearest, (x, y)) = tops[-2:]
        if high_nearest > high_near * _DECREASES:
            raise Undecided(
                f"A $(x,y)\\approx{shown_point(x, y)}$ la funció encara val ${decimal(high_nearest)}$ i no sembla que tendeixi a 0: la "
                "fita, que baixa molt a poc a poc, no ho deixa decidir."
            )
    return None


def _extreme_points(expr: sp.Expr) -> Iterator[tuple[sp.Expr, sp.Expr]]:
    """Where |expr| is largest on the lines x = +-s and y = +-s, for a few small s, when expr or its square is a rational
    function (with |x|, |y| allowed): the real roots of its derivative along the line. A ridge as thin as the one of
    x^6/(x^6+(y-x-x^2)^2) slips by any grid of angles, not by these."""
    for s in _EXTREME_DISTANCES:
        for fixed, free in ((X, Y), (Y, X)):
            for side in (s, -s):
                on_line = expr.subs(fixed, side)
                # |y| splits the line in two halves, each with its own formula.
                for half in (1, -1) if on_line.has(sp.Abs, sp.sign) else (0,):
                    formula = on_line.subs({sp.Abs(free): half * free, sp.sign(free): half})
                    for root in _critical_points(formula, free):
                        if root * half >= 0 and abs(root) <= sp.Rational(1, 4):
                            yield (side, root) if fixed == X else (root, side)


def _critical_points(on_line: sp.Expr, var: sp.Symbol) -> list[sp.Expr]:
    try:
        for form in (on_line, sp.expand(on_line**2)):
            if (
                form.is_rational_function(var)
                and not form.atoms(sp.Function)
                and expanded_degree(form) <= MAX_EXPANDED_DEGREE
            ):
                slope = sp.fraction(sp.cancel(sp.diff(sp.cancel(form), var)))[0]
                return real_roots(slope, var) if sp.Poly(slope, var).degree() <= MAX_EXTREME_DEGREE else []
    except Exception:  # no roots found: the grid is all there is, and the verdict only says "plausible"
        return []
    return []


_BELOW_EVERY_CONSTANT = sp.Float("1e-30")
_FAR_BELOW = sp.Rational(1, 10**100)
_FIRST_RAY = (sp.Integer(2) * T, T)
_RAYS: tuple[tuple[int, int], ...] = (*DIRECTIONS, (-1, 0), (0, -1), (-1, -1), (-1, 1), (3, 1), (1, 3), (-3, 2))
_CURVE_FAMILY: tuple[tuple[int, int, int], ...] = tuple((p, c, s) for p in (2, 3) for c in (1, -1, 2) for s in (1, -1))


def _refuted_on_curves(ctx: Ctx, expr: sp.Expr) -> str | None:
    """Why expr does not tend to 0 at the origin, found on a fixed curve, on one where a part of expr is 0, or on a path given
    anywhere in the submission."""
    exact = dict.fromkeys((*zero_curves(expr), *readable_paths(ctx), _FIRST_RAY))
    for px, py in dict.fromkeys((*exact, *_rays_in_every_sector(expr), *_fixed_curves())):
        on_curve = at(expr, px, py)
        # A sympy limit takes up to a second: on the other curves, only where the numbers do not already go to 0.
        if (px, py) not in exact and _numbers_go_to_zero(on_curve):
            continue
        lim = limit(on_curve, T, "+")
        curve = f"camí $({sp.latex(px)}, {sp.latex(py)})$"
        if lim.exists is False:
            return f"Pel {curve} no té límit quan $t\\to0^+$, i hauria de tendir a 0: la fita no pot ser certa."
        is_zero = None if lim.value is None else compare(lim.value, sp.Integer(0))
        if is_zero is False:
            return f"Pel {curve} tendeix a ${tex(lim.value)} \\ne 0$: la fita no pot ser certa."
        if is_zero is None and not _numbers_go_to_zero(on_curve):
            raise Undecided(f"El verificador no pot calcular el límit pel {curve}, on hauria de ser 0.")
    return None


def _rays_in_every_sector(expr: sp.Expr) -> Iterator[tuple[sp.Expr, sp.Expr]]:
    slopes, complete = slopes_to_try(at(expr, H, M * H))
    rays = [(sp.Integer(1), m) for m in slopes]
    for u, w in rays if complete else (*rays, *probe_directions()):
        yield u * T, w * T
        yield -u * T, -w * T


def _fixed_curves() -> Iterator[tuple[sp.Expr, sp.Expr]]:
    for u, w in _RAYS:
        yield sp.Integer(u) * T, sp.Integer(w) * T
    # Both branches of y = c x^p and x = c y^p: the curves tangent to an axis where a discontinuity hides from rays.
    for p, c, s in _CURVE_FAMILY:
        yield s * T, c * T**p
        yield c * T**p, s * T


def _numbers_go_to_zero(on_curve: sp.Expr) -> bool:
    """Smaller, far below any radius of the grid, than every constant that a formula may have: 10^-5 (1 + 20 t) is small and
    decreases, but not down to that."""
    value = value_at(on_curve, {T: _FAR_BELOW}) if exp_depth(on_curve) < 2 else None
    return value is not None and abs(value) < _BELOW_EVERY_CONSTANT
