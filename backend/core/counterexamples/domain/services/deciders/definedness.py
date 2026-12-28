"""f must be a real function defined on the whole plane minus the origin.

The formula itself says where it can fail: a denominator that is 0, an even root or a logarithm of a negative number.
Each of these conditions is proved from its shape (`signs`), or decided over the whole plane (`plane`), or refuted at
exact points, or left open. The points tried prove nothing: with an open condition no property passes."""

import math
from collections.abc import Callable, Iterator
from typing import Literal, NamedTuple

import sympy as sp

from core.counterexamples.domain.services.deciders.context import InvalidFunction, Undecided, X, Y, at, computed
from core.counterexamples.domain.services.deciders.degree import MAX_EXPANDED_DEGREE, expanded_degree
from core.counterexamples.domain.services.deciders.numeric import float_function, real, safe, value_at
from core.counterexamples.domain.services.deciders.plane import Point, never_zero_off_origin, nowhere_negative
from core.counterexamples.domain.services.deciders.real import must_not_be_negative
from core.counterexamples.domain.services.deciders.sampling import (
    HUG_POWERS,
    PROBE_DIRECTIONS,
    SWEEP_ANGLES,
    SWEEP_RADII,
)
from core.counterexamples.domain.services.deciders.signs import (
    common_zero,
    never_negative,
    positive_against_the_worst_case,
    positive_off_origin,
    value_range,
)
from core.counterexamples.domain.services.deciders.wording import shown_point
from core.counterexamples.domain.values.submission import exp_depth

CONDITION_RADII = (0.1, 1e-3, 1e-6, 1.5, 10.0)
BISECTIONS = 50
_LINE_STEP, _LINE_POINTS = 0.0125, 800
_GRID_STEP, _GRID_POINTS, _DESCENT_STEPS = 0.25, 40, 80
# Where a condition that changes no sign is looked for: (x-1)^2 + (y-1)^2 is 0 at a point no curve leads to.
_LATTICE = tuple(sp.Rational(k, 2) for k in range(-6, 7))
_HOLE = (
    "ha de ser una funció real a tot $\\mathbb{R}^2\\setminus\\{(0,0)\\}$. Escriu-la amb denominadors que només "
    "s'anul·lin a l'origen (p. ex. $\\sin(1/(x^2+y^2))$ en lloc de $\\sin(1/x)$)."
)
_NOT_REAL = (
    "ha de ser una funció real a tot $\\mathbb{R}^2\\setminus\\{(0,0)\\}$, i una arrel d'índex parell o un logaritme "
    "d'un nombre negatiu no ho és. Posa-hi un valor absolut o un quadrat (p. ex. $\\sqrt{|x|}$). Les arrels d'índex "
    "senar sí que són reals: $\\sqrt[3]{xy}$ val $-1$ a $(1,-1)$."
)
_TOTAL_FUNCTIONS = (
    sp.exp, sp.sin, sp.cos, sp.atan, sp.sinh, sp.cosh, sp.tanh, sp.Abs, sp.sign, sp.floor, sp.Max, sp.Min,
)  # fmt: skip


class _Condition(NamedTuple):
    """`expr` is not 0, or is not negative; for a "power", expr is not 0 where `exponent` is not positive."""

    kind: Literal["not_zero", "not_negative", "power"]
    expr: sp.Expr
    exponent: sp.Expr = sp.Integer(0)


def check_defined(g: sp.Expr, typed: sp.Expr) -> bool:
    """Raises InvalidFunction where f is not a real function off the origin; True when it is proved to be one, False when
    that rests on the points tried. `typed` is f before sympy simplifies it: x*y/y is not defined on y = 0."""
    try:
        conditions = list(_conditions(typed))
    except _Unknown:
        conditions, proved = [], False
    else:
        # A list, not a generator: every condition is checked, so a later one that fails is still found.
        proved = all([_holds(c) for c in dict.fromkeys(conditions)])
    if not proved:
        _probe(g)
    return proved


class _Unknown(Exception):
    """A part of the formula whose domain this module does not know."""


def _conditions(e: sp.Basic) -> Iterator[_Condition]:
    for a in e.args:
        yield from _conditions(a)
    for radicand in must_not_be_negative(e):
        yield _Condition("not_negative", radicand)
    if isinstance(e, sp.Pow):
        exponent = computed(e.exp)
        if exponent.is_number and exponent.is_positive is not True:
            yield from _factors(computed(e.base))
        elif not exponent.is_number:
            yield _Condition("power", computed(e.base), exponent)
    elif isinstance(e, sp.log):
        yield from _factors(computed(e.args[0]))
    elif isinstance(e, sp.tan):
        yield from _inside_a_branch(computed(e.args[0]))
    elif e.args and not isinstance(e, (sp.Add, sp.Mul, sp.asin, sp.acos, *_TOTAL_FUNCTIONS)) and not e.is_number:
        raise _Unknown


def _inside_a_branch(angle: sp.Expr) -> Iterator[_Condition]:
    """tan is defined at the angle, wherever it goes."""
    lo, hi = value_range(angle)
    if (lo + sp.pi / 2).is_positive and (sp.pi / 2 - hi).is_positive:
        return
    if angle.is_polynomial(X, Y) and not angle.is_number:
        raise InvalidFunction(f"$\\tan({sp.latex(angle)})$ no està definida a tot arreu fora de l'origen: $f$ {_HOLE}")
    if angle.is_rational_function(X, Y) and nowhere_negative(sp.Rational(9, 4) - angle**2).holds:
        return  # |angle| <= 3/2 < pi/2
    yield _Condition("not_zero", sp.cos(angle))


def _factors(e: sp.Basic) -> Iterator[_Condition]:
    """e is not 0, as conditions on its factors: (y - x^2)^2 never changes sign, but y - x^2 does."""
    if isinstance(e, sp.Mul):
        for a in e.args:
            yield from _factors(a)
    elif isinstance(e, sp.Pow) and e.exp.is_number:
        if e.exp.is_positive:  # a negative power is never 0, and its base has its own condition
            yield from _factors(e.base)
    elif isinstance(e, (sp.Abs, sp.sign, sp.atan, sp.sinh, sp.tanh, sp.asin)):
        yield from _factors(e.args[0])
    elif isinstance(e, sp.log):
        yield from _factors(e.args[0] - 1)
    elif isinstance(e, sp.exp) or (e.is_number and e.is_nonzero):
        return
    elif (exponent := _exponent_at_one(e)) is not None:
        yield from _factors(exponent)
    elif isinstance(e, sp.Add) and not positive_off_origin(e) and (split := _split(e)) is not None:
        yield from (_Condition("not_zero", f) for f in split)
    else:
        yield _Condition("not_zero", e)  # type: ignore[arg-type]


def _exponent_at_one(e: sp.Basic) -> sp.Expr | None:
    """u for c exp(u) - c, which is 0 exactly where u is."""
    if not isinstance(e, sp.Add) or len(e.args) != 2:
        return None
    constant, term = e.as_independent(X, Y, as_Add=True)
    factor, power = term.as_independent(X, Y, as_Add=False)
    return power.args[0] if isinstance(power, sp.exp) and (constant + factor).is_zero else None  # type: ignore


def _split(e: sp.Expr) -> list[sp.Expr] | None:
    """The irreducible factors of the numerator of a rational function; None when e is not one, or is too big."""
    if not e.is_rational_function(X, Y) or expanded_degree(e) > MAX_EXPANDED_DEGREE:
        return None
    try:
        numerator = sp.Poly(sp.fraction(sp.together(e))[0], X, Y, domain="QQ")
        factors = numerator.factor_list()[1]
    except (sp.PolynomialError, sp.CoercionFailed, NotImplementedError):
        return None
    # The factor as the student wrote it when there is only one: expanded, floats lose the sign of (y-x^4)^2+x^20.
    return [f.as_expr() for f, _ in factors] if len(factors) > 1 or any(n > 1 for _, n in factors) else None


def _holds(c: _Condition) -> bool:
    """True when proved, False when open; raises InvalidFunction at an exact point where the condition fails."""
    if c.kind == "not_negative":
        if never_negative(c.expr) or positive_off_origin(c.expr):
            return True
        found = nowhere_negative(c.expr)
        if found.holds:
            return True
        if found.where is not None:
            raise InvalidFunction(f"$f$ no és real a {_shown(found.where)}: {_NOT_REAL}")
        negative = _signs(c.expr).get(False)
        if negative is not None:
            x, y = negative
            raise InvalidFunction(f"$f$ no és real a $(x,y)\\approx{shown_point(x, y)}$: {_NOT_REAL}")
        return False
    if c.kind == "power":
        return _power_holds(c.expr, c.exponent)
    if positive_off_origin(c.expr) or positive_off_origin(-c.expr):
        return True
    shown = sp.latex(c.expr)
    for found in (never_zero_off_origin(c.expr), common_zero(c.expr)):
        if found.holds:
            return True
        if found.where is not None:
            raise InvalidFunction(
                f"${shown}$ apareix en un denominador (o en un logaritme) i s'anul·la fora de l'origen, a "
                f"{_shown(found.where)}: $f$ {_HOLE}"
            )
    if positive_against_the_worst_case(c.expr) or positive_against_the_worst_case(-c.expr):
        return True
    seen = _signs(c.expr)
    if len(seen) == 2:
        if _jumps(float_function(c.expr, (X, Y)), seen[True], seen[False]):
            raise Undecided(
                f"El denominador de $f$, ${shown}$, canvia de signe fent un salt, i no s'ha pogut decidir "
                "si s'anul·la en algun punt."
            )
        raise InvalidFunction(
            f"${shown}$ apareix en un denominador (o en un logaritme) i s'anul·la en alguna corba fora de l'origen: "
            f"$f$ {_HOLE}"
        )
    for x in _LATTICE:
        for y in _LATTICE:
            if (x or y) and at(c.expr, x, y).is_zero:
                raise InvalidFunction(
                    f"${shown}$ apareix en un denominador (o en un logaritme) i s'anul·la a $({sp.latex(x)}, "
                    f"{sp.latex(y)})$: $f$ {_HOLE}"
                )
    if (touched := _touches_zero(c.expr)) is not None:
        raise Undecided(
            f"El denominador de $f$, ${shown}$, sembla que s'anul·la a prop de ${shown_point(*touched)}$. "
            "Fes-ne servir un que només pugui valer 0 a l'origen."
        )
    return False


def _power_holds(base: sp.Expr, exponent: sp.Expr) -> bool:
    """0^u is 0 for u > 0, and has no value for any other u."""
    if positive_off_origin(base) or positive_off_origin(exponent) or never_zero_off_origin(base).holds:
        return True
    where = None
    if never_negative(exponent):
        found = common_zero(sp.Abs(base) + exponent)
        if positive_off_origin(sp.Abs(base) + exponent) or found.holds:
            return True
        where = found.where
    points = ((x, y) for x in _LATTICE for y in _LATTICE if x or y)
    where = where or next((p for p in points if at(base, *p).is_zero and at(exponent, *p).is_nonpositive), None)
    if where is not None:
        raise InvalidFunction(
            f"A {_shown(where)} la base de ${sp.latex(sp.Pow(base, exponent))}$ és 0 i l'exponent no és positiu, i la "
            f"potència no està definida: $f$ {_HOLE}"
        )
    return False


def _shown(point: Point) -> str:
    if all(isinstance(v, sp.Rational) and v.q <= 100 for v in point):
        return f"$({sp.latex(point[0])}, {sp.latex(point[1])})$"
    return f"$(x,y)\\approx{shown_point(*point)}$"


def _touches_zero(e: sp.Expr) -> tuple[float, float] | None:
    """A point where |e| comes down to 0 without changing sign, as 1 + sin(x) does, found with floats on the axes, the
    diagonals and a grid: enough to doubt, not to decide."""
    e_num = float_function(e, (X, Y))
    for u, w in ((1, 0), (0, 1), (1, 1), (1, -1)):

        def size(t: float, u: int = u, w: int = w) -> float:
            v = real(safe(e_num, u * t, w * t))
            return math.inf if v is None else abs(v)

        steps = [_LINE_STEP * k for k in range(-_LINE_POINTS, _LINE_POINTS + 1)]
        sizes = [size(t) for t in steps]
        for k in range(1, len(steps) - 1):
            if not sizes[k] <= min(sizes[k - 1], sizes[k + 1]) or abs(steps[k]) < 2 * _LINE_STEP:
                continue
            a, b = steps[k - 1], steps[k + 1]
            for _ in range(BISECTIONS):
                p, q = a + (b - a) / 3, b - (b - a) / 3
                a, b = (a, q) if size(p) < size(q) else (p, b)
            if size((a + b) / 2) < 1e-13 * max(sizes[k - 1], sizes[k + 1]):
                return u * (a + b) / 2, w * (a + b) / 2
    return _touches_zero_on_the_grid(e_num)


def _touches_zero_on_the_grid(e_num: Callable[..., object]) -> tuple[float, float] | None:
    """The same for a zero in the open plane, as that of 2 + sin(x) + cos(y): from each lowest point of a grid, down by
    halving steps."""

    def size(p: tuple[float, float]) -> float:
        v = real(safe(e_num, *p))
        return math.inf if v is None else abs(v)

    ks = range(-_GRID_POINTS, _GRID_POINTS + 1)
    sizes = {(i, j): size((i * _GRID_STEP, j * _GRID_STEP)) for i in ks for j in ks}
    around = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]
    for (i, j), here in sizes.items():
        near = [sizes.get((i + a, j + b), -math.inf) for a, b in around]
        if here > min(near) or not math.isfinite(here):
            continue
        point, best, step = (i * _GRID_STEP, j * _GRID_STEP), here, _GRID_STEP / 2
        for _ in range(_DESCENT_STEPS):
            lower = min(((point[0] + a * step, point[1] + b * step) for a, b in around), key=size)
            if size(lower) < best:
                point, best = lower, size(lower)
            else:
                step /= 2
        # Down to the origin itself there is nothing to doubt.
        if best < 1e-13 * max(near) and math.hypot(*point) > 1:
            return point
    return None


def _signs(e: sp.Expr) -> dict[bool, tuple[float, float]]:
    """A point where e is positive (True) and one where it is negative (False), those that are found. Near the origin
    first, then away from it.

    e is kept as written (no expansion: (y-x^4)^2+x^20 expanded loses its sign to rounding), floats only find
    candidates, and a sign counts only once confirmed at an exact point."""
    try:
        e_num = float_function(e, (X, Y))
    except Exception:
        return {}
    seen: dict[bool, tuple[float, float]] = {}
    for r in CONDITION_RADII:
        thetas = (
            *SWEEP_ANGLES,
            *(b + s * r**p for b in (0.0, math.pi / 2, math.pi, 3 * math.pi / 2) for s in (1, -1) for p in HUG_POWERS),
        )
        for theta in thetas:
            x, y = r * math.cos(theta), r * math.sin(theta)
            v = real(safe(e_num, x, y))
            if v is None or not math.isfinite(v) or v == 0 or (v > 0) in seen:
                continue
            exact = value_at(e, {X: sp.Rational(x), Y: sp.Rational(y)})
            if exact is not None and exact != 0:
                seen[bool(exact > 0)] = (x, y)
            if len(seen) == 2:
                return seen
    return seen


def _probe(g: sp.Expr) -> None:
    """f at many points, when its domain is not proved: on a fine sweep of angles with floats, then along the probe
    directions. A point counts as a hole only when the exact value there is not a real number: x^60/(x^60+y^60) is 0/0 in
    floats, and exp(1/(x^2+y^2)) too big for one."""
    try:
        f_num = float_function(g, (X, Y))
    except Exception:
        f_num = None
    # exp(exp(1/r^2)) has no exact value that fits in memory at the small radii.
    nested = exp_depth(g) >= 2
    for r in SWEEP_RADII if f_num is not None and not nested else ():
        for theta in SWEEP_ANGLES:
            x, y = r * math.cos(theta), r * math.sin(theta)
            value = real(safe(f_num, x, y))  # type: ignore[arg-type]
            if value is None and value_at(g, {X: sp.Rational(x), Y: sp.Rational(y)}) is None:
                raise InvalidFunction(f"$f$ no està definida a $(x,y)\\approx{shown_point(x, y)}$: {_HOLE}")
    for u, w in PROBE_DIRECTIONS:
        for h in (sp.Rational(1, 10),) if nested else (sp.Rational(1, 10), sp.Rational(1, 1000)):
            if value_at(g, {X: h * u, Y: h * w}) is None:
                raise InvalidFunction(f"$f$ no està definida a $({sp.latex(h * u)}, {sp.latex(h * w)})$: {_HOLE}")


def _jumps(f: Callable[..., object], a: tuple[float, float], b: tuple[float, float]) -> bool:
    """Whether f, of opposite signs at a and b, goes from one to the other without getting close to zero: the sign
    change is followed by bisection along the segment."""
    start_a, start_b = real(safe(f, *a)), real(safe(f, *b))
    if start_a is None or start_b is None:
        return False
    at_a, at_b = start_a, start_b
    for _ in range(BISECTIONS):
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        value = real(safe(f, *middle))
        if value is None or value == 0:
            return False
        if (value > 0) == (at_a > 0):
            a, at_a = middle, value
        else:
            b, at_b = middle, value
    # Against the larger start: a starting point on the curve itself has only rounding noise for a value.
    return max(abs(at_a), abs(at_b)) > 0.01 * max(abs(start_a), abs(start_b))
