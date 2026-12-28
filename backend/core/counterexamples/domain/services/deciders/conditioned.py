"""Tema 6: extrema of f conditioned to the variety M = {y = x^2}, at the origin.

On M everything is a function of one variable, phi(t) = f(t, t^2), so the sign of phi(t) - f(0,0) on each side of 0 is
read from its first nonzero coefficient, a one-variable limit. The second-order properties need the second partials:
they are only computed for an f that is smooth by construction (see `smooth`)."""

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
from core.counterexamples.domain.services.deciders.one_variable import compare, limit, sign_near_zero
from core.counterexamples.domain.services.deciders.paths import paths
from core.counterexamples.domain.values.properties import VARIETY
from core.counterexamples.domain.values.verdict import VerdictStatus

MAX_ORDER = 12
_ENTIRE = (sp.exp, sp.sin, sp.cos, sp.sinh, sp.cosh, sp.tanh, sp.atan)
_ZERO = sp.Integer(0)


def at_origin(e: sp.Basic) -> sp.Expr:
    value = e.subs([(X, _ZERO), (Y, _ZERO)])
    assert isinstance(value, sp.Expr)
    return value


def _smooth_by_construction(e: sp.Basic) -> bool:
    """Built from polynomials with operations that keep the second derivatives continuous near the origin. Sufficient,
    not necessary."""
    if not e.free_symbols or isinstance(e, sp.Symbol):
        return True
    if isinstance(e, (sp.Abs, sp.sign)):  # flat or odd around 0 only: away from it, u or -u
        return _smooth_by_construction(e.args[0]) and _sign(at_origin(e.args[0])) is not None
    if (rest := _without_smooth_corners(e)) is not None:
        return _smooth_by_construction(rest)
    if not all(_smooth_by_construction(a) for a in e.args):
        return False
    if isinstance(e, (sp.Add, sp.Mul, *_ENTIRE)):
        return True
    if isinstance(e, sp.log):
        return _sign(at_origin(e.args[0])) == 1
    if isinstance(e, sp.tan):
        return _sign(at_origin(sp.cos(e.args[0]))) is not None
    if isinstance(e, (sp.asin, sp.acos)):
        return _sign(at_origin(1 - e.args[0] ** 2)) == 1  # type: ignore[operator]
    if isinstance(e, sp.Pow) and e.exp.is_number:
        if e.exp.is_Integer and e.exp.is_nonnegative:
            return True
        sign = _sign(at_origin(e.base))
        return sign == 1 or (sign == -1 and e.exp.is_Integer is True)
    return isinstance(e, sp.Pow) and _sign(at_origin(e.base)) == 1


def _without_smooth_corners(e: sp.Basic) -> sp.Expr | None:
    """|u|^p u^k with p + k > 2 has continuous second derivatives although |u| has a corner: x^3 |x|, |x|^3. So have
    sign(u) u^3, max(u, 0)^3 and |u| sign(u), which is u. What is left of the product e without those factors; None when e
    has no such factor."""
    powers = [f.as_base_exp() for f in sp.Mul.make_args(e)]  # type: ignore[arg-type]
    for corner in dict.fromkeys(b for b, _ in powers if isinstance(b, (sp.Abs, sp.sign, sp.Max, sp.Min))):
        u = _which_corner(corner)
        if u is None or not _smooth_by_construction(u):
            continue
        alike = (corner,) if isinstance(corner, (sp.Max, sp.Min)) else (sp.Abs(u), sp.sign(u), u)
        used = {b: p for b, p in powers if b in alike}
        if not all(p.is_positive and (p.is_Integer or isinstance(b, (sp.Abs, sp.Max))) for b, p in used.items()):
            continue
        order = sum(p for b, p in used.items() if not isinstance(b, sp.sign))
        same_parity = u in alike and sp.Mod(used.get(sp.Abs(u), 0) - used.get(sp.sign(u), 0), 2) == 0
        if order > 2 or (same_parity and order > 0):
            return sp.Mul(*(b**p for b, p in powers if b not in used))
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
    """Leaves in the context the form of f that is smooth to the eye, for the partials computed after it."""
    if not _smooth_by_construction(ctx.g):
        # x**2*y/y and the like: the same function without the hole.
        simpler = sp.cancel(ctx.g) if ctx.g.is_rational_function(X, Y) else ctx.g
        if not _smooth_by_construction(simpler):
            raise Undecided(
                "No es pot garantir que $f$ sigui $\\mathcal{C}^2$ a prop de l'origen. Fes-la amb polinomis, $\\exp$, "
                "$\\sin$, $\\cos$, $\\log$ o quocients amb el denominador no nul a l'origen."
            )
        ctx.g = simpler
    value = sp.simplify(at_origin(ctx.g))
    if compare(value, ctx.c) is False:
        return (
            "falla",
            f"$f$ no és contínua: a prop de l'origen tendeix a ${tex(value)}$, però $f(0,0) = {tex(ctx.c)}$.",
        )
    if compare(value, ctx.c) is None:
        raise Undecided("El verificador no pot comparar el límit de $f$ a l'origen amb $f(0,0)$.")
    return "ok", "$f$ es fa amb operacions que mantenen contínues les segones derivades a prop de l'origen."


def _require_smooth(ctx: Ctx) -> None:
    status, detail = smooth(ctx)
    if status != "ok":
        raise BadFunction(detail)


def _partial(ctx: Ctx, *variables: sp.Symbol) -> sp.Expr:
    value = sp.simplify(at_origin(sp.diff(ctx.g, *variables)))
    if not value.is_real:
        raise Undecided("El verificador no ha pogut calcular les derivades a l'origen.")
    return value


def _gradient(ctx: Ctx) -> tuple[sp.Expr, sp.Expr]:
    _require_smooth(ctx)
    fx, fy = _partial(ctx, X), _partial(ctx, Y)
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
    fxx, fxy, fyy = _partial(ctx, X, X), _partial(ctx, X, Y), _partial(ctx, Y, Y)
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
    _require_smooth(ctx)
    fxx, _, _ = _hessian(ctx)
    return (
        "ok" if not _is_zero(fxx) and _sign(sp.N(fxx, 30)) == 1 else "falla",
        f"$T_M(0,0)=\\langle(1,0)\\rangle$ i $q_{{Hf(0,0)}}(1,0) = {tex(fxx)}$.",
    )


def f_hessian_semidefinite(ctx: Ctx) -> tuple[VerdictStatus, str]:
    """q >= 0 on the plane: both diagonal terms and the determinant are >= 0."""
    _require_smooth(ctx)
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
    """The signs of phi(t) for t -> 0- and t -> 0+, by its first nonzero coefficient; None if phi is identically 0."""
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
    before, after = sign_near_zero(phi.subs(T, -T), T), sign_near_zero(phi, T)  # type: ignore[arg-type]
    if before and after:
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
    relation = {1: ">", -1: "<"}
    if sides == (wanted, wanted):
        return "ok", f"Sobre $M$, $f(t,t^2){relation[wanted]}f(0,0)$ per a $t\\ne0$ petit: és un {name}."
    found = " i ".join(f"$f(t,t^2){relation[s]}f(0,0)$ per a $t{side}0$" for s, side in zip(sides, "<>", strict=True))
    return "falla", f"Sobre $M$, a prop de l'origen, {found}."


def strict_minimum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    return _strict(ctx, 1, "mínim local condicionat estricte")


def strict_maximum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    return _strict(ctx, -1, "màxim local condicionat estricte")


def no_conditioned_extremum(ctx: Ctx) -> tuple[VerdictStatus, str]:
    sides = _on_variety(ctx)
    if sides is None:
        return "falla", "$f$ és constant sobre $M$, i l'origen n'és un màxim i un mínim (no estrictes)."
    if sides[0] == sides[1]:
        return "falla", f"L'origen és un {'mínim' if sides[0] > 0 else 'màxim'} local de $f$ condicionat a $M$."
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
    if signs == {1, -1}:
        return "ok", "Tan a prop de l'origen com es vulgui hi ha valors de $f$ més grans i més petits que $f(0,0)$."
    return "indeterminat", (
        "Cal un camí on $f>f(0,0)$ i un altre on $f<f(0,0)$, tots dos per a $t>0$ petit. Els camins donats no ho proven."
    )
