"""Tema 6: extrema of f conditioned to the variety M = {y = x^2}, at the origin.

On M everything is a function of one variable, phi(t) = f(t, t^2), so the sign of phi(t) - f(0,0) on each side of 0 is
read from its first nonzero coefficient, a one-variable limit. The second-order properties need the second partials:
they are only computed for an f that is smooth by construction (see `_smooth_form`)."""

import sympy as sp

from core.counterexamples.domain.services.deciders.context import (
    MISSING_CERTIFICATE,
    BadCertificate,
    BadFunction,
    Ctx,
    T,
    Undecided,
    X,
    Y,
    at,
    parse_expression,
    tex,
)
from core.counterexamples.domain.services.deciders.one_variable import compare, limit, sign_by_shape, sign_near_zero
from core.counterexamples.domain.services.deciders.paths import paths
from core.counterexamples.domain.services.deciders.signs import never_negative
from core.counterexamples.domain.values.properties import VARIETY
from core.counterexamples.domain.values.verdict import VerdictStatus

MAX_ORDER = 12
_ENTIRE = (sp.exp, sp.sin, sp.cos, sp.sinh, sp.cosh, sp.tanh, sp.atan)
_ZERO = sp.Integer(0)
_AFTER = sp.Dummy("t", positive=True)
_RELATION = {1: ">", -1: "<", 0: "="}


def _smooth_form(e: sp.Expr) -> sp.Expr | None:
    """A formula without corners that has the value and the first and second derivatives of e at the origin; None unless e
    is shown to have continuous second derivatives near it. Sufficient, not necessary.

    The derivatives are never taken on e itself: sympy differentiates |x| sign(x), which is x, as if sign(0) = 0 were the
    limit of sign(x), and gets 0."""
    if not e.free_symbols or isinstance(e, sp.Symbol):
        return e
    if isinstance(e, (sp.Abs, sp.sign, sp.Max, sp.Min)):
        return _away_from_the_corner(e)
    for form_of in (_without_corners, _composed, _even_power, _even_series):
        if (form := form_of(e)) is not None:
            return form
    return None


def _composed(e: sp.Expr) -> sp.Expr | None:
    args = [form for a in e.args if (form := _smooth_form(a)) is not None]  # type: ignore[arg-type]
    if len(args) < len(e.args) or not _keeps_smooth(e):
        return None
    form = e.func(*args)
    assert isinstance(form, sp.Expr)
    return form


def _keeps_smooth(e: sp.Expr) -> bool:
    """The last operation of e is smooth at the value that its arguments have at the origin."""
    if isinstance(e, (sp.Add, sp.Mul, *_ENTIRE)):
        return True
    inside = at(e.args[0], 0, 0)  # type: ignore[arg-type]
    if isinstance(e, sp.log):
        return _sign(inside) == 1
    if isinstance(e, sp.tan):
        return _sign(sp.cos(inside)) is not None
    if isinstance(e, (sp.asin, sp.acos)):
        return _sign(1 - inside**2) == 1
    if not isinstance(e, sp.Pow):
        return False
    if e.exp.is_Integer:
        return e.exp.is_nonnegative or _sign(inside) is not None
    return _sign(inside) == 1


def _even_power(e: sp.Expr) -> sp.Expr | None:
    """u^q, u >= 0 and q > 1, as (x^2 + y^2)^(3/2), where u is 0 at the origin. |grad u|^2 <= C u for a u >= 0 with continuous
    second derivatives, so those of u^q are of the size of u^(q-1): continuous, and 0 at the origin."""
    if not isinstance(e, sp.Pow) or not e.exp.is_number or not (e.exp - 1).is_positive or not never_negative(e.base):
        return None
    return _ZERO if _zero_square(sp.sqrt(e.base)) is not None else None


def _even_series(e: sp.Expr) -> sp.Expr | None:
    """cos(w), and products with sin(w)/w: power series in w^2, smooth wherever w^2 is, as for w = sqrt(x^2 + y^2). w^2 >= 0
    is 0 at the origin with its gradient, so there the terms from w^4 on add nothing."""
    if isinstance(e, (sp.cos, sp.cosh)):
        square = _zero_square(e.args[0])  # type: ignore[arg-type]
        return None if square is None else 1 + (square if isinstance(e, sp.cosh) else -square) / 2
    for factor in sp.Mul.make_args(e):
        sine, power = factor.as_base_exp()
        if not isinstance(sine, (sp.sin, sp.sinh)) or not (power.is_Integer and power.is_positive):
            continue
        w: sp.Expr = sine.args[0]  # type: ignore[assignment]
        square, rest = _zero_square(w), _smooth_form(e / factor * w**power)
        if square is not None and rest is not None:
            return rest * (1 + (square if isinstance(sine, sp.sinh) else -square) / 6) ** power
    return None


def _zero_square(w: sp.Expr) -> sp.Expr | None:
    """The smooth form of w^2 when it has one, and it is 0 at the origin."""
    square = _smooth_form(w**2)  # type: ignore[arg-type]
    return square if square is not None and at(square, 0, 0).is_zero else None


def _away_from_the_corner(e: sp.Expr) -> sp.Expr | None:
    """|u|, sign(u), max(u, v) or min(u, v) where u(0,0) != 0, or u(0,0) != v(0,0): near the origin it is u, -u, 1..."""
    if isinstance(e, (sp.Abs, sp.sign)):
        u = _smooth_form(e.args[0])  # type: ignore[arg-type]
        side = None if u is None else _sign(at(u, 0, 0))
        if u is None or side is None:
            return None
        return sp.Integer(side) if isinstance(e, sp.sign) else side * u
    if len(e.args) != 2:
        return None
    first, second = (_smooth_form(a) for a in e.args)  # type: ignore[arg-type]
    if first is None or second is None:
        return None
    side = _sign(at(first - second, 0, 0))
    if side is None:
        return None
    return first if (side == 1) == isinstance(e, sp.Max) else second


def _without_corners(e: sp.Expr) -> sp.Expr | None:
    """The smooth form of a product with |u|, sign(u) or max(u, 0) where u is 0 at the origin; None when it has no such
    factor, or they leave a corner.

    |u|^p sign(u)^q u^k with p and q of the same parity is u^(p+k). With another parity and p + k > 2, as in |u|^3, it is 0
    with its first and second derivatives wherever u is: so is the product at the origin, and 0 is its form there."""
    powers = [f.as_base_exp() for f in sp.Mul.make_args(e)]
    for corner in dict.fromkeys(b for b, _ in powers if isinstance(b, (sp.Abs, sp.sign, sp.Max, sp.Min))):
        u = _which_corner(corner)
        smooth_u = None if u is None else _smooth_form(u)
        if u is None or smooth_u is None or not at(smooth_u, 0, 0).is_zero:
            continue
        alike = (corner,) if isinstance(corner, (sp.Max, sp.Min)) else (sp.Abs(u), sp.sign(u), u)
        used = {b: p for b, p in powers if b in alike}
        if not all(p.is_positive and (p.is_Integer or isinstance(b, (sp.Abs, sp.Max))) for b, p in used.items()):
            continue
        order = sum((p for b, p in used.items() if not isinstance(b, sp.sign)), _ZERO)
        same_parity = u in alike and sp.Mod(used.get(sp.Abs(u), 0) - used.get(sp.sign(u), 0), 2) == 0
        rest = _smooth_form(sp.Mul(*(b**p for b, p in powers if b not in used)))
        if rest is None:
            continue
        if same_parity and order > 0:
            return smooth_u**order * rest
        if order > 2:
            return _ZERO
    return None


def _which_corner(e: sp.Expr) -> sp.Expr | None:
    """The u of |u|, sign(u), max(u, 0) and min(u, 0)."""
    if isinstance(e, (sp.Abs, sp.sign)):
        return e.args[0]  # type: ignore[return-value]
    others = [a for a in e.args if a != 0]
    return others[0] if len(others) == 1 else None  # type: ignore[return-value]


def _is_zero(value: sp.Expr) -> bool:
    zero = compare(value, _ZERO)
    if zero is None:
        raise Undecided(f"El verificador no pot decidir si ${tex(value)}$ és $0$.")
    return zero


def _sign(value: sp.Expr) -> int | None:
    """1 or -1; None if it is 0 or sympy cannot tell."""
    return 1 if value.is_positive else -1 if value.is_negative else None


def smooth(ctx: Ctx) -> tuple[VerdictStatus, str]:
    _required_form(ctx)
    return "ok", "$f$ es fa amb operacions que mantenen contínues les segones derivades a prop de l'origen."


def _required_form(ctx: Ctx) -> sp.Expr:
    """The smooth form of f, to differentiate at the origin. BadFunction when f is not continuous there."""
    form = _smooth_form(ctx.g)
    if form is None and ctx.g.is_rational_function(X, Y):  # x**2*y/y and the like: the same function without the hole
        form = _smooth_form(sp.cancel(ctx.g))
    if form is None:
        raise Undecided(
            "No es pot garantir que $f$ sigui $\\mathcal{C}^2$ a prop de l'origen. Fes-la amb polinomis, $\\exp$, "
            "$\\sin$, $\\cos$, $\\log$ o quocients amb el denominador no nul a l'origen."
        )
    value = sp.simplify(at(form, 0, 0))
    same = compare(value, ctx.c)
    if same is None:
        raise Undecided("El verificador no pot comparar el límit de $f$ a l'origen amb $f(0,0)$.")
    if not same:
        raise BadFunction(
            f"$f$ no és contínua: a prop de l'origen tendeix a ${tex(value)}$, però $f(0,0) = {tex(ctx.c)}$."
        )
    return form


def _partial(form: sp.Expr, *variables: sp.Symbol) -> sp.Expr:
    value = sp.simplify(at(sp.diff(form, *variables), 0, 0))  # type: ignore[arg-type]
    if not value.is_real:
        raise Undecided("El verificador no ha pogut calcular les derivades a l'origen.")
    return value


def _gradient(ctx: Ctx) -> tuple[sp.Expr, sp.Expr]:
    form = _required_form(ctx)
    fx, fy = _partial(form, X), _partial(form, Y)
    ctx.log(f"\\nabla f(0,0) = ({tex(fx)}, {tex(fy)}), \\quad \\nabla\\Phi(0,0) = (0, 1)")
    return fx, fy


def _multiplier(ctx: Ctx) -> sp.Expr:
    """lambda with grad f = lambda grad Phi at the origin."""
    fx, fy = _gradient(ctx)
    if not _is_zero(fx):
        raise BadFunction(
            f"$\\nabla f(0,0) = ({tex(fx)}, {tex(fy)})$ no és proporcional a $\\nabla\\Phi(0,0) = (0,1)$: "
            "no hi ha multiplicador."
        )
    ctx.log(f"\\lambda = {tex(fy)}")
    return fy


def lagrange_point(ctx: Ctx) -> tuple[VerdictStatus, str]:
    return "ok", f"$\\nabla f(0,0) = \\lambda\\nabla\\Phi(0,0)$ amb $\\lambda = {tex(_multiplier(ctx))}$."


def gradient_nonzero(ctx: Ctx) -> tuple[VerdictStatus, str]:
    fx, fy = _gradient(ctx)
    shown = f"$\\nabla f(0,0) = ({tex(fx)}, {tex(fy)})$"
    return ("falla", f"{shown}.") if _is_zero(fx) and _is_zero(fy) else ("ok", f"{shown} $\\ne (0,0)$.")


def gradient_zero(ctx: Ctx) -> tuple[VerdictStatus, str]:
    fx, fy = _gradient(ctx)
    shown = f"$\\nabla f(0,0) = ({tex(fx)}, {tex(fy)})$"
    return ("ok", f"{shown}.") if _is_zero(fx) and _is_zero(fy) else ("falla", f"{shown} $\\ne (0,0)$.")


def _hessian(ctx: Ctx) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
    form = _required_form(ctx)
    fxx, fxy, fyy = _partial(form, X, X), _partial(form, X, Y), _partial(form, Y, Y)
    ctx.log(f"Hf(0,0) = \\begin{{pmatrix}}{tex(fxx)}&{tex(fxy)}\\\\{tex(fxy)}&{tex(fyy)}\\end{{pmatrix}}")
    return fxx, fxy, fyy


def _hessian_of_lagrangian(ctx: Ctx) -> tuple[sp.Expr, sp.Expr, sp.Expr]:
    """HF with F = f - lambda Phi. H Phi = diag(-2, 0)."""
    multiplier = _multiplier(ctx)
    fxx, fxy, fyy = _hessian(ctx)
    a = sp.simplify(fxx + 2 * multiplier)
    ctx.log(f"HF(0,0) = \\begin{{pmatrix}}{tex(a)}&{tex(fxy)}\\\\{tex(fxy)}&{tex(fyy)}\\end{{pmatrix}}")
    return a, fxy, fyy


def f_hessian_positive_on_tangent(ctx: Ctx) -> tuple[VerdictStatus, str]:
    fxx, _, _ = _hessian(ctx)
    return (
        "ok" if not _is_zero(fxx) and _sign(sp.N(fxx, 30)) == 1 else "falla",
        f"$T_M(0,0)=\\langle(1,0)\\rangle$ i $q_{{Hf(0,0)}}(1,0) = {tex(fxx)}$.",
    )


def f_hessian_semidefinite(ctx: Ctx) -> tuple[VerdictStatus, str]:
    """q >= 0 on the plane: both diagonal terms and the determinant are >= 0."""
    a, b, d = _hessian(ctx)
    det = sp.simplify(a * d - b**2)
    for name, value in (("f_{xx}(0,0)", a), ("f_{yy}(0,0)", d), ("\\det Hf(0,0)", det)):
        if not _is_zero(value) and _sign(sp.N(value, 30)) != 1:
            return "falla", f"${name} = {tex(value)} < 0$: $q_{{Hf(0,0)}}$ pren valors negatius."
    return "ok", (
        f"$f_{{xx}}(0,0) = {tex(a)}$, $f_{{yy}}(0,0) = {tex(d)}$ i $\\det Hf(0,0) = {tex(det)}$ són $\\ge0$: "
        "$q_{Hf(0,0)}$ no pren cap valor negatiu."
    )


def lagrangian_null_on_tangent(ctx: Ctx) -> tuple[VerdictStatus, str]:
    a, _, _ = _hessian_of_lagrangian(ctx)
    return "ok" if _is_zero(a) else "falla", f"$T_M(0,0)=\\langle(1,0)\\rangle$ i $q_{{HF(0,0)}}(1,0) = {tex(a)}$."


def lagrangian_indefinite(ctx: Ctx) -> tuple[VerdictStatus, str]:
    a, b, d = _hessian_of_lagrangian(ctx)
    det = sp.simplify(a * d - b**2)
    if det.is_negative:
        return "ok", f"$\\det HF(0,0) = {tex(det)} < 0$: $q_{{HF(0,0)}}$ és indefinida."
    if det.is_nonnegative:
        return "falla", f"$\\det HF(0,0) = {tex(det)} \\ge 0$: $q_{{HF(0,0)}}$ no és indefinida."
    raise Undecided("El verificador no pot decidir el signe de $\\det HF(0,0)$.")


def _sides(ctx: Ctx, phi: sp.Expr, name: str) -> tuple[int, int] | None:
    """The signs of phi(t) for t -> 0- and t -> 0+, 0 on a side where phi is 0; None if phi is identically 0."""
    if sp.simplify(phi) == 0:
        ctx.log(f"{name} = 0")
        return None
    shown = sp.factor(sp.expand(phi)) if phi.is_polynomial(T) else sp.simplify(phi)
    ctx.log(f"{name} = {sp.latex(shown)}")
    if phi.is_polynomial(T):  # the lowest power decides, whatever its order
        (order,), lowest = sp.Poly(phi, T).terms()[-1]
        sign = _sign(lowest)
        if sign is not None:
            return sign * (-1) ** order, sign
    on_each_side = phi.subs(T, -_AFTER), phi.subs(T, _AFTER)
    before, after = (sign_by_shape(side) for side in on_each_side)  # type: ignore[arg-type]
    if before is not None and after is not None:
        return before, after
    for order in range(1, MAX_ORDER + 1):
        right = _coefficient(phi, order, "+")
        if right is None:
            break
        if compare(right, _ZERO) is True:
            continue
        left = _coefficient(phi, order, "-")
        after, before = _sign(right), None if left is None else _sign(left)
        if after is None or before is None:
            break
        ctx.log(f"\\lim_{{t\\to0}} \\frac{{{name}}}{{t^{{{order}}}}} = {tex(right)}")
        return before * (-1) ** order, after
    before, after = (sign_near_zero(side, _AFTER) for side in on_each_side)  # type: ignore[arg-type]
    if before is not None and after is not None:
        return before, after
    raise Undecided("El verificador no ha pogut trobar el signe a prop de l'origen.")


def _coefficient(phi: sp.Expr, order: int, side: str) -> sp.Expr | None:
    found = limit(phi / T**order, T, side)
    return found.value if found.exists is True else None


def _on_variety(ctx: Ctx) -> tuple[int, int] | None:
    px, py = (parse_expression(c, {"t"}, "M") for c in VARIETY)
    return _sides(ctx, at(ctx.g, px, py) - ctx.c, "f(t,t^2)-f(0,0)")


def _strict(ctx: Ctx, wanted: int, name: str) -> tuple[VerdictStatus, str]:
    sides = _on_variety(ctx)
    if sides is None:
        return "falla", "$f$ és constant sobre $M$: l'extrem no és estricte."
    if sides == (wanted, wanted):
        return "ok", f"Sobre $M$, $f(t,t^2){_RELATION[wanted]}f(0,0)$ per a $t\\ne0$ petit: és un {name}."
    found = " i ".join(f"$f(t,t^2){_RELATION[s]}f(0,0)$ per a $t{side}0$" for s, side in zip(sides, "<>", strict=True))
    return "falla", f"Sobre $M$, a prop de l'origen, {found}."


def strict_minimum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    return _strict(ctx, 1, "mínim local condicionat estricte")


def strict_maximum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    return _strict(ctx, -1, "màxim local condicionat estricte")


def no_conditioned_extremum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    sides = _on_variety(ctx)
    if sides is None:
        return "falla", "$f$ és constant sobre $M$, i l'origen n'és un màxim i un mínim (no estrictes)."
    if set(sides) != {1, -1}:
        not_strict = " (no estricte)" if 0 in sides else ""
        return (
            "falla",
            f"L'origen és un {'mínim' if sum(sides) > 0 else 'màxim'} local de $f$ condicionat a $M${not_strict}.",
        )
    return "ok", "Sobre $M$, $f-f(0,0)$ canvia de signe a l'origen."


def no_free_extremum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    """By witnesses: along the student's paths f takes values above and below f(0,0) as near the origin as wanted."""
    if not ctx.cert.given_paths:
        raise Undecided(MISSING_CERTIFICATE)
    signs: set[int] = set()
    for i, px, py in paths(ctx):
        # t = s^6 covers the same points for t > 0, and makes sqrt(t) and cbrt(t) powers of s.
        half = sp.Dummy("s", positive=True)
        in_s: sp.Expr = sp.powdenest((at(ctx.g, px, py) - ctx.c).subs(T, half**6))  # type: ignore[assignment]
        phi = in_s.subs(half, T)
        try:
            sides = _sides(ctx, phi, f"f({sp.latex(px)},{sp.latex(py)})-f(0,0)")
        except Undecided as e:
            raise BadCertificate(f"No s'ha pogut trobar el signe de $f-f(0,0)$ pel camí {i}.") from e
        if sides is not None:
            signs.add(sides[1])
    if signs >= {1, -1}:
        return "ok", "Tan a prop de l'origen com es vulgui hi ha valors de $f$ més grans i més petits que $f(0,0)$."
    return "indeterminat", (
        "Cal un camí on $f>f(0,0)$ i un altre on $f<f(0,0)$, tots dos per a $t>0$ petit. Els camins donats no ho proven."
    )
