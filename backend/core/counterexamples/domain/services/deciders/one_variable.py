"""One-variable limits with sympy, cross-checked numerically, the sign near 0, and exact comparison of values."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

import sympy as sp

from core.counterexamples.domain.services.deciders.cross_check import (
    SMALL,
    numerically_elsewhere,
    numerically_unsettled,
    signs,
)
from core.counterexamples.domain.services.deciders.degree import MAX_EXPANDED_DEGREE, expanded_degree
from core.counterexamples.domain.services.deciders.numeric import value_at
from core.counterexamples.domain.services.deciders.signs import never_negative, value_range


@dataclass(frozen=True)
class Limit:
    """`exists`: True finite limit, False no finite limit (different side limits, oscillation, infinite), None
    sympy could not tell. `value` is there only for a finite limit; `towards` is oo or -oo when the limit is that one."""

    exists: bool | None
    value: sp.Expr | None = None
    towards: sp.Expr | None = None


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


_T = sp.Dummy("t", positive=True)
_CORNERS = (sp.Abs, sp.sign, sp.floor, sp.Max, sp.Min)


def limit(expr: sp.Expr, var: sp.Symbol, side: str = "+-") -> Limit:
    """The limit as var -> 0. With |u|, sign(u), floor(u) or 0^u each side is taken on its own, where most of them are u,
    -u or a constant. The other variables are generic, except SMALL: it is as near 0 as one likes, and var nearer."""
    if not expr.has(*_CORNERS) and not any(p.base.is_zero for p in expr.atoms(sp.Pow)):
        return _limit(expr, var, side)
    if _squeezed_to_zero(expr, var, side):  # t max(0, u): which one the maximum is does not matter
        return Limit(True, sp.Integer(0))
    return joined([_limit(_without_jumps(expr.subs(var, s * _T)), _T, "+") for s in signs(side)])


def joined(sides: list[Limit]) -> Limit:
    """The limit on both sides from the limit on each one."""
    if len(sides) == 1:
        return sides[0]
    right, left = sides
    if right.exists is False or left.exists is False:
        return Limit(False, towards=right.towards if right.towards == left.towards else None)
    if right.value is None or left.value is None:
        return Limit(None)
    same = compare(right.value, left.value)
    return right if same else Limit(same)


def _without_jumps(e: sp.Expr) -> sp.Expr:
    """e with every sign(u) and floor(u) that is constant for small t > 0 replaced by its value, and every Max and Min by
    the one of its arguments that it is there, innermost first."""
    out = e.replace(lambda j: isinstance(j, (sp.sign, sp.floor)), _constant_near_zero)
    out = out.replace(lambda m: isinstance(m, (sp.Max, sp.Min)), _chosen_near_zero)
    assert isinstance(out, sp.Expr)
    return out


def _nearest(e: sp.Basic) -> sp.Symbol | None:
    """The variable of e that tends to 0 first; None when e has no such variable, or has a generic one."""
    if not e.free_symbols or not e.free_symbols <= {_T, SMALL}:
        return None
    return _T if _T in e.free_symbols else SMALL


def _chosen_near_zero(extreme: sp.Expr) -> sp.Expr:
    if _nearest(extreme) is None:
        return extreme
    wanted = 1 if isinstance(extreme, sp.Max) else -1
    chosen, *others = extreme.args
    for other in others:
        sign = sign_near_zero(other - chosen, _T)  # type: ignore[operator]
        if sign is None:
            return extreme
        if sign == wanted:
            chosen = other
    return chosen  # type: ignore[return-value]


def _constant_near_zero(jump: sp.Expr) -> sp.Expr:
    u = jump.args[0]
    if not isinstance(u, sp.Expr) or (var := _nearest(u)) is None:
        return jump
    if isinstance(jump, sp.sign):
        sign = sign_near_zero(u, var)
        return jump if sign is None else sp.Integer(sign)
    settled = limit(u, var, "+").value
    if settled is None:
        return jump
    if settled.has(SMALL):  # it moves with SMALL, so it is an integer at none of its values near 0
        return _constant_near_zero(sp.floor(settled))
    if not settled.is_real or settled.is_integer is None:
        return jump
    below = sp.floor(settled)
    sign = sign_near_zero(u - below, var) if settled.is_integer else 1
    return jump if sign is None else below + min(sign, 0)


def _limit(expr: sp.Expr, var: sp.Symbol, side: str) -> Limit:
    if (exact := _exact_limit(expr, var, side)) is not None:
        return exact
    found = _limit_by_sympy(expr, var, side)
    # For atan(1/(h^2 (a^2 + b^2))) sympy gives logarithms of i.
    if found.exists is None or (found.value is not None and found.value.has(sp.I)):
        return _limit_from_the_parts(expr, var, side, _limit) or found
    return found


def _exact_limit(expr: sp.Expr, var: sp.Symbol, side: str) -> Limit | None:
    """The limit when rules are enough to find it. None when they are not: then it is for sympy, far slower."""
    if (by_term := _limit_of_leading_term(expr, var, side)) is not None:
        return by_term
    if (value := _by_continuity(expr, var)) is not None:
        return Limit(True, sp.simplify(value))
    if _squeezed_to_zero(expr, var, side):
        return Limit(True, sp.Integer(0))
    whole = _floor_against_zero(expr, var, side)
    if isinstance(whole, sp.Expr):
        return _exact_limit(whole, var, side)
    return _limit_from_the_parts(expr, var, side, _exact_limit)


def _floor_against_zero(expr: sp.Expr, var: sp.Symbol, side: str) -> sp.Expr | None:
    """v u for v floor(u), when v tends to 0: they differ in less than |v|."""
    jump = next((a for a in sp.Mul.make_args(expr) if isinstance(a, sp.floor)), None)
    if jump is None:
        return None
    rest = _product_without(expr, [jump])
    found = _exact_limit(rest, var, side)
    return rest * jump.args[0] if found is not None and found.value == 0 else None  # type: ignore[operator]


def _limit_from_the_parts(
    expr: sp.Expr, var: sp.Symbol, side: str, limit_of: Callable[[sp.Expr, sp.Symbol, str], Limit | None]
) -> Limit | None:
    """The limit of a sum, a product, a power, an exponential, a logarithm, an arctangent or a tanh from those of its parts;
    None when one of them is not known, or they do not give it (0 times oo)."""
    if isinstance(expr, sp.Mul):  # (h atan(1/h^2) + h)/h, term by term
        expanded = sp.expand_mul(expr)
        assert isinstance(expanded, sp.Expr)
        expr = expanded
    if isinstance(expr, (sp.Add, sp.Mul)):
        limits: list[Limit] = []
        for part in _parts(expr, var, side):
            found = limit_of(part, var, side)
            if found is None or (found.value is None and found.towards is None):
                return None
            limits.append(found)
        values = [found.value for found in limits if found.value is not None]
        if len(values) == len(limits):
            return Limit(True, sp.simplify(expr.func(*values)))
        return _infinite_product(limits) if isinstance(expr, sp.Mul) else None
    if isinstance(expr, sp.Pow) and expr.exp.free_symbols and never_negative(expr.base):
        inside = limit_of(expr.exp * sp.log(expr.base), var, side)
        return None if inside is None else _exponential(inside)
    if not isinstance(expr, (sp.exp, sp.atan, sp.tanh, sp.log)):
        return None
    inside = limit_of(expr.args[0], var, side)  # type: ignore[arg-type]
    if inside is None:
        return None
    if isinstance(expr, sp.exp):
        return _exponential(inside)
    if isinstance(expr, (sp.atan, sp.tanh)):
        if inside.value is not None:
            return Limit(True, sp.simplify(expr.func(inside.value)))
        end = sp.pi / 2 if isinstance(expr, sp.atan) else sp.Integer(1)
        return None if inside.towards is None else Limit(True, end if inside.towards == sp.oo else -end)
    return Limit(False, towards=sp.oo) if inside.towards == sp.oo else None


def _parts(expr: sp.Expr, var: sp.Symbol, side: str) -> list[sp.Expr]:
    """The terms of a sum; the factors of a product, with those that behave as powers of t as one: t/sqrt(t^2 + t^4) is not
    0 times oo."""
    args: list[sp.Expr] = list(expr.args)  # type: ignore[arg-type]
    if not isinstance(expr, sp.Mul):
        return args
    others = [a for a in args if _leading_term(a, var, side) is None]
    return [_product_without(expr, others), *others] if len(others) < len(args) else args


def _exponential(inside: Limit) -> Limit | None:
    """The limit of exp(u) from that of u; None when that one is not known."""
    if inside.value is not None:
        return Limit(True, sp.simplify(sp.exp(inside.value)))
    if inside.towards is None:
        return None
    return Limit(True, sp.Integer(0)) if inside.towards == -sp.oo else Limit(False, towards=sp.oo)


def _infinite_product(limits: list[Limit]) -> Limit | None:
    """p log(t), with p > 0, tends to -oo however small p is; the numbers do not show it."""
    factors = [found.value if found.value is not None else found.towards for found in limits]
    signs_of_all = [None if f is None else _sign(_generic(f)) for f in factors]
    if None in signs_of_all:
        return None
    return Limit(False, towards=math.prod(s for s in signs_of_all if s is not None) * sp.oo)


def _limit_by_sympy(expr: sp.Expr, var: sp.Symbol, side: str) -> Limit:
    lim = _sympy_limit(expr, var, side)
    if lim is None:
        return Limit(None)
    if isinstance(lim, _DoesNotExist):
        return Limit(False) if numerically_unsettled(expr, var, side) else Limit(None)
    if _unbounded_or_oscillating(lim):
        # sympy reads sin(A)^2 + cos(A)^2 with A blowing up as AccumBounds(0, 2): an equivalent form may show the
        # limit. One level of rewrites, each handed straight to sympy (rewriting a rewrite ping-pongs between
        # expand and simplify), and a finite answer only if the numbers do not contradict it: simplify turns
        # sign(h^2)/h into a Piecewise whose sympy limit is 0.
        for form in _rewritten(expr):
            retry = _sympy_limit(form, var, side)
            if isinstance(retry, sp.Expr) and not _unbounded_or_oscillating(retry):
                value = sp.simplify(retry)
                if not numerically_elsewhere(expr, var, side, value):
                    return Limit(True, value)
        # sympy's "no limit" is a proof only if f visibly keeps oscillating (or jumping, or growing) at every scale.
        infinite = lim if lim in (sp.oo, -sp.oo) else None
        return Limit(False, towards=infinite) if numerically_unsettled(expr, var, side) else Limit(None)
    value = sp.simplify(lim)
    if numerically_elsewhere(expr, var, side, value):
        return Limit(None)
    return Limit(True, value)


def _limit_of_leading_term(expr: sp.Expr, var: sp.Symbol, side: str) -> Limit | None:
    """The limit of an expression that behaves as c var^n, exact, and far cheaper than sympy's. The parameters are taken
    generic. None if that term is not found."""
    if (term := _leading_term(expr, var, side)) is None:
        return None
    order, coefficient = term
    if coefficient.is_zero or order > 0:
        return Limit(True, sp.Integer(0))
    if _may_be_zero(coefficient):
        return Limit(None)
    if order == 0:
        return Limit(True, coefficient)
    sides = {_sign(_generic(coefficient) * s**order) for s in signs(side)}
    sign = sides.pop()
    return Limit(False, towards=sign * sp.oo if sign and not sides else None)


def _squeezed_to_zero(expr: sp.Expr, var: sp.Symbol, side: str) -> bool:
    """A factor that tends to 0 times bounded ones, such as sin(1/t); or a positive power of t times logarithms of powers of
    t, which grow more slowly than any power."""
    factors = sp.Mul.make_args(expr)
    bounded = [a for a in factors if a.has(var) and all(v.is_finite for v in value_range(a))]
    logarithms = [a for a in factors if _is_power_of_a_logarithm(a, var)]
    if not bounded and not logarithms:
        return False
    rest = _product_without(expr, [*bounded, *logarithms])
    if logarithms:
        term = _leading_term(rest, var, side)
        return term is not None and bool(term[0] > 0)
    found = _exact_limit(rest, var, side)
    return found is not None and found.value == 0


def _product_without(expr: sp.Expr, factors: list[sp.Expr]) -> sp.Expr:
    """The other factors of expr. A division may not take one out: sympy joins the exponents of exp(u) exp(-u - t^2)."""
    return sp.Mul(*(a for a in sp.Mul.make_args(expr) if a not in factors))


def _is_power_of_a_logarithm(e: sp.Basic, var: sp.Symbol) -> bool:
    """log(u)^n, n > 0, with a rational u: |log(u)| is at most a constant times |log(t)|."""
    base, n = e.as_base_exp() if isinstance(e, sp.Expr) else (e, sp.Integer(0))
    if not isinstance(base, sp.log) or not base.has(var) or not n.is_positive or not n.is_number:
        return False
    term = _first_term(base.args[0], var)  # type: ignore[arg-type]
    return term is not None and not term[1].is_zero and not _may_be_zero(term[1])


def _leading_term(e: sp.Expr, var: sp.Symbol, side: str) -> tuple[sp.Expr, sp.Expr] | None:
    """(n, c) when e behaves as c var^n near 0: rational functions, analytic ones, and their products and powers."""
    if (term := _first_term(e, var) or first_taylor_term(e, var)) is not None:
        return term
    if isinstance(e, sp.Mul):
        terms = [_leading_term(a, var, side) for a in e.args]  # type: ignore[arg-type]
        if None in terms:
            return None
        orders, coefficients = zip(*(t for t in terms if t is not None), strict=True)
        return sp.Add(*orders), sp.Mul(*coefficients)
    if isinstance(e, sp.Pow) and e.exp.is_Rational and (term := _leading_term(e.base, var, side)) is not None:
        order, c = term
        if e.exp.is_Integer and _generic(c).is_nonzero:
            return order * e.exp, c**e.exp
        # sqrt(h^2) is h only for h > 0.
        return (order * e.exp, c**e.exp) if side == "+" and _generic(c).is_positive else None
    return None


_ANALYTIC = (sp.Add, sp.Mul, sp.exp, sp.sin, sp.cos, sp.sinh, sp.cosh, sp.tanh, sp.atan)
_MAX_TAYLOR = 6


def first_taylor_term(e: sp.Expr, var: sp.Symbol) -> tuple[sp.Expr, sp.Expr] | None:
    """(n, c) when c var^n is the first term that is not 0 in the Taylor series of e at 0. None when e is not made of analytic
    functions, or that term is not among the first ones."""
    if not all(
        isinstance(node, _ANALYTIC)
        or node.is_Atom
        or (isinstance(node, sp.Pow) and node.exp.is_Integer and node.exp > 0)
        for node in sp.preorder_traversal(e)
    ):
        return None
    derivative = e
    for order in range(_MAX_TAYLOR):
        coefficient = sp.simplify(derivative.subs(var, 0) / sp.factorial(order))
        if coefficient != 0:
            return None if _may_be_zero(coefficient) else (sp.Integer(order), coefficient)
        derivative = sp.diff(derivative, var)
    return None


def _first_term(expr: sp.Expr, var: sp.Symbol) -> tuple[sp.Expr, sp.Expr] | None:
    """(n, c) when expr is a rational function that behaves as c var^n near 0, read from the lowest powers of its numerator
    and denominator. Its coefficients may have roots; not when it is unclear whether one of them is 0."""
    if (
        expr.atoms(sp.NumberSymbol, sp.Float, sp.Function)
        or expr.has(sp.I, sp.zoo, sp.oo, -sp.oo, sp.nan)
        or any(p.free_symbols and not p.exp.is_Integer for p in expr.atoms(sp.Pow))
        or expanded_degree(expr) > MAX_EXPANDED_DEGREE
    ):
        return None
    try:
        num, den = (sp.Poly(part, var) for part in sp.fraction(sp.cancel(sp.together(expr))))
    except (sp.PolynomialError, NotImplementedError):
        return None
    if num.is_zero or all(sp.simplify(c) == 0 for c in num.coeffs()):
        return sp.Integer(0), sp.Integer(0)
    lowest = [_lowest_term(part) for part in (num, den)]
    if None in lowest:
        return None
    (top_power, top), (bottom_power, bottom) = (term for term in lowest if term is not None)
    return sp.Integer(top_power - bottom_power), sp.simplify(top / bottom)


def _lowest_term(p: sp.Poly) -> tuple[int, sp.Expr] | None:
    for (power,), coefficient in reversed(p.terms()):
        value = coefficient if coefficient.is_Rational else sp.simplify(coefficient)
        if value.is_zero:
            continue
        return None if _may_be_zero(value) else (power, value)
    return None


def _may_be_zero(number: sp.Expr) -> bool:
    """A combination of radicals so close to 0 that it may be 0 without sympy seeing it."""
    return bool(number.is_number and not number.is_Rational and abs(sp.N(number, 60)) < sp.Float("1e-50"))


def _sign(number: sp.Expr) -> int | None:
    """None for 0, and for an expression with parameters."""
    return 1 if number.is_extended_positive else -1 if number.is_extended_negative else None


_CONTINUOUS = (sp.Add, sp.Mul, sp.Abs, sp.sin, sp.cos, sp.exp, sp.atan, sp.sinh, sp.cosh, sp.tanh, sp.Max, sp.Min)


def _by_continuity(expr: sp.Expr, var: sp.Symbol) -> sp.Expr | None:
    """The value at var = 0 of an expression continuous there, which is its limit; None when that is not clear. sympy
    gives sign(x) for |x - y|/(|x| + |y|) as y -> 0, which is 1. The other variables are generic, so not 0."""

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
        if isinstance(e, sp.Pow) and e.exp.is_number and e.exp.is_real:
            there = e.base.subs(var, 0)
            return there.is_positive is True or (
                (there.is_nonzero is True or bool(e.exp.is_positive))
                and (e.exp.is_Integer is True or there.is_nonnegative is True)
            )
        return False

    named = _generic(expr, var)
    if not continuous(named):
        return None
    value = named.subs(var, 0).subs([(_nonzero(s), s) for s in expr.free_symbols - {var}])
    return value if isinstance(value, sp.Expr) and not value.has(sp.nan, sp.zoo, sp.oo, -sp.oo) else None


def _generic(expr: sp.Expr, var: sp.Symbol | None = None) -> sp.Expr:
    """expr with every variable but var known not to be 0."""
    named = expr.subs([(s, _nonzero(s)) for s in expr.free_symbols - {var}])
    assert isinstance(named, sp.Expr)
    return named


@cache
def _nonzero(s: sp.Basic) -> sp.Basic:
    return s if s.is_positive else sp.Dummy(str(s), real=True, nonzero=True)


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


_S = sp.Dummy("s", positive=True)
_CLOSE = (sp.Rational(1, 7 * 10**4), sp.Rational(1, 7 * 10**6))
_MAX_ORDER = 1000


def sign_near_zero(e: sp.Expr, t: sp.Symbol) -> int | None:
    """The sign of e for every small enough t > 0: 1, -1, or 0 when e is identically 0 there. None when it is not decided:
    it may change sign as near 0 as one likes, or the first term of e is not found."""
    if t not in e.free_symbols and SMALL in e.free_symbols:
        return sign_near_zero(e, SMALL)
    # t = s^6 covers the same points, and makes sqrt(t) and cbrt(t) powers of s.
    in_s = sp.powdenest(sp.sympify(_without_jumps(e.subs(t, _T)).subs(_T, _S**6)))
    assert isinstance(in_s, sp.Expr)
    if in_s.is_zero or sp.simplify(in_s) == 0:
        return 0
    if (sign := sign_by_shape(in_s)) is not None:
        return sign
    if (lowest_power := _lowest_power(in_s)) is not None:
        return _sign_of_coefficient(lowest_power)
    if (term := _first_term(in_s, _S)) is not None:
        return _sign_of_coefficient(term[1])
    return _sign_from_a_limit(in_s)


def sign_by_shape(e: sp.Expr) -> int | None:
    """The sign of e near 0, in positive variables, when its factors or its lowest power show it: t^2 (2 + sin(1/t)) + t^4 is
    positive, and has no limit over t^2."""
    if isinstance(e, sp.Mul):
        factors = [sign_by_shape(a) for a in e.args]  # type: ignore[arg-type]
        return None if None in factors else math.prod(s for s in factors if s is not None)
    lowest, highest = value_range(e)
    if e.is_positive or lowest.is_extended_positive:
        return 1
    if e.is_negative or highest.is_extended_negative:
        return -1
    return _sign_of_lowest_power(e) if isinstance(e, sp.Add) and len(e.free_symbols) == 1 else None


def _sign_of_lowest_power(e: sp.Add) -> int | None:
    """For a sum of bounded functions times powers of t, when what multiplies the lowest power stays away from 0."""
    (t,) = e.free_symbols
    coefficients: dict[sp.Expr, sp.Expr] = {}
    for term in e.args:
        powers = [f for f in sp.Mul.make_args(term) if f.as_base_exp()[0] == t]
        q = sp.Add(*(f.as_base_exp()[1] for f in powers))
        rest = _product_without(term, powers)
        if not q.is_Rational or not all(v.is_finite for v in value_range(rest)):
            return None
        coefficients[q] = coefficients.get(q, sp.Integer(0)) + rest
    lowest, highest = value_range(min(coefficients.items())[1])
    return 1 if _sign(lowest) == 1 else -1 if _sign(highest) == -1 else None


def _sign_of_coefficient(c: sp.Expr) -> int | None:
    if SMALL in c.free_symbols:
        return sign_near_zero(c, SMALL)
    return None if _may_be_zero(c) else _sign(c)


def _lowest_power(e: sp.Expr) -> sp.Expr | None:
    """The coefficient of the lowest power of s in a sum of terms c s^q, q rational; None if e is not one. That term is the
    largest near 0 whatever the coefficients: s^(3/2)/10^6 against 10^6 s^(5/3)."""
    coefficients: dict[sp.Expr, sp.Expr] = {}
    for term in sp.Add.make_args(e):
        c, power = term.as_independent(_S, as_Add=False)
        base, q = power.as_base_exp()
        if not c.free_symbols <= {SMALL} or (power != 1 and (base != _S or not q.is_Rational)):
            return None
        q = sp.Integer(0) if power == 1 else q
        coefficients[q] = coefficients.get(q, sp.Integer(0)) + c
    return next((c for _, c in sorted(coefficients.items()) if not c.is_zero), None)


def _sign_from_a_limit(e: sp.Expr) -> int | None:
    """The numbers suggest which power of s the first term has. The proof is an exact limit: e/s^n has the sign of its limit
    when that is not 0. For what is no power of s, such as 1/log(s) and exp(-1/s), 1/e tends to oo or to -oo."""
    far, near = (value_at(e, {_S: s}) for s in _CLOSE)
    if not far or not near or sp.sign(far) != sp.sign(near):
        return None
    order = sp.Integer(round(sp.log(far / near) / sp.log(_CLOSE[0] / _CLOSE[1])))
    for scaled in (e / _S**order, 1 / e) if abs(order) <= _MAX_ORDER else (1 / e,):
        found = limit(scaled, _S, "+")
        if found.value is not None and (sign := _sign_of_coefficient(found.value)):
            return sign
        if found.towards is not None and _sign(found.towards) == sp.sign(near):
            return _sign(found.towards)
    return None


def compare(a: sp.Expr, b: sp.Expr) -> bool | None:
    """True only when sympy simplifies a - b to 0; False when a - b is clearly nonzero at an exact sample point
    (60 digits, so a perturbation of 1e-15 is seen); None otherwise. No numeric tolerance can make "equal" true.
    With SMALL, the two are compared where it is near 0."""
    try:
        d = sp.simplify(a - b)
    except Exception:
        return None
    if d == 0:
        return True
    if d.is_nonzero:  # exp(-1000), too
        return False
    if d.free_symbols == {SMALL}:
        sign = sign_near_zero(d, SMALL)
        return None if sign is None else sign == 0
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
