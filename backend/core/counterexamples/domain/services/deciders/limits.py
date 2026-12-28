"""The limit properties: along paths, along every line through the origin, the iterated limits."""

import sympy as sp

from core.counterexamples.domain.services.deciders.context import (
    MISSING_CERTIFICATE,
    Ctx,
    H,
    M,
    Undecided,
    X,
    Y,
    at,
    describe,
    tex,
)
from core.counterexamples.domain.services.deciders.directions import generic_limit, path_slopes, special_slopes
from core.counterexamples.domain.services.deciders.one_variable import Limit, compare, limit, sign_near_zero
from core.counterexamples.domain.services.deciders.paths import paths
from core.counterexamples.domain.services.deciders.sampling import SLOPES
from core.counterexamples.domain.values.verdict import VerdictStatus


def _missing_paths(ctx: Ctx) -> None:
    if not ctx.cert.given_paths:
        raise Undecided(MISSING_CERTIFICATE)


def limit_refuted(ctx: Ctx, against_value: bool) -> tuple[VerdictStatus, str]:
    """By paths: no limit along one, two different limits, or (for discontinuity) a limit other than f(0,0)."""
    _missing_paths(ctx)
    found: list[tuple[int, sp.Expr]] = []
    unknown = False
    for i, px, py in paths(ctx):
        lim = ctx.along(ctx.g, px, py, i)
        if lim.exists is False:
            return "ok", f"Pel camí {i} el límit no existeix."
        if lim.exists is None or lim.value is None:
            unknown = True
            continue
        if against_value and compare(lim.value, ctx.c) is False:
            return "ok", f"Pel camí {i} el límit és ${tex(lim.value)} \\ne f(0,0) = {tex(ctx.c)}$."
        found.append((i, lim.value))
    if len(found) == 2 and compare(found[0][1], found[1][1]) is False:
        return "ok", f"Els dos camins donen límits diferents: ${tex(found[0][1])}$ i ${tex(found[1][1])}$."
    if unknown:
        raise Undecided("El verificador no ha pogut calcular el límit per algun camí.")
    if against_value:
        return (
            "indeterminat",
            "Pels camins donats el límit és $f(0,0)$: no proven la discontinuïtat. Busca un camí on no ho sigui.",
        )
    if len(found) == 1:
        return "indeterminat", (
            f"Pel camí donat el límit existeix (${tex(found[0][1])}$). Un sol camí només prova que el límit no "
            "existeix si per ell no té límit: afegeix un segon camí amb un límit diferent."
        )
    return "indeterminat", "Els dos camins tenen el mateix límit: no proven que el límit no existeixi."


def lines_at_value(ctx: Ctx) -> tuple[VerdictStatus, str]:
    status, detail = lines_agree(ctx)
    if status not in ("ok", "plausible"):
        return status, detail
    common = limit(at(ctx.g, 0, H), H)
    if common.value is not None and compare(common.value, ctx.c) is False:
        return "falla", f"El límit per les rectes és ${tex(common.value)}$, però $f(0,0) = {tex(ctx.c)}$."
    return status, detail


class _LineWithoutLimit(Exception):
    pass


def _along(ctx: Ctx, m: sp.Expr, label: str) -> sp.Expr:
    """The limit along y=mx. Raises _LineWithoutLimit when it does not exist, Undecided when sympy cannot tell."""
    return _value(limit(at(ctx.g, H, m * H), H), label)


def _value(lim: Limit, label: str) -> sp.Expr:
    if lim.exists is False:
        raise _LineWithoutLimit(f"Per la recta ${label}$ el límit no existeix.")
    if lim.exists is None or lim.value is None:
        raise Undecided(f"El verificador no ha pogut calcular el límit per la recta ${label}$.")
    return lim.value


def _different(first: sp.Expr, label: str, value: sp.Expr) -> tuple[VerdictStatus, str]:
    return "falla", f"Per $x=0$ el límit és ${tex(first)}$ i per ${label}$ és ${tex(value)}$."


def lines_agree(ctx: Ctx) -> tuple[VerdictStatus, str]:
    try:
        return _lines_agree(ctx)
    except _LineWithoutLimit as e:
        return "falla", str(e)


def _lines_agree(ctx: Ctx) -> tuple[VerdictStatus, str]:
    vertical = limit(at(ctx.g, 0, H), H)
    ctx.log(f"\\text{{Recta }} x=0: {describe(vertical)}")
    first = _value(vertical, "x=0")
    special, complete = special_slopes(at(ctx.g, H, M * H))
    generic = generic_limit(at(ctx.g, H, M * H))
    # With every special slope known and a limit for the generic one, the other fixed lines add nothing.
    known = complete and generic.exists is True
    # Every fixed line has to have its limit before any two are compared.
    fixed = [(_line_label(m), _along(ctx, m, _line_label(m))) for m in (SLOPES[:3] if known else SLOPES)]
    for label, value in fixed:
        if compare(value, first) is False:
            return _different(first, label, value)
    for m in dict.fromkeys([*special, *path_slopes(ctx)]):
        label = f"y={sp.latex(m)}\\,x"
        value = _along(ctx, m, label)
        if compare(value, first) is False:
            return _different(first, label, value)
    shown = Limit(generic.exists, generic.value.subs(M, sp.Symbol("m"))) if generic.value is not None else generic
    ctx.log(f"\\text{{Recta }} y=mx: {describe(shown)}")
    if generic.exists is True and generic.value is not None:
        same = compare(generic.value, first)
        if same is False:
            return "falla", f"Per la recta $y=mx$ el límit és ${tex(generic.value)}$: depèn de $m$."
        # "ok" only when every slope where sympy's generic answer could change has been tried.
        if same is True and complete:
            return "ok", f"Per totes les rectes el límit és ${tex(first)}$."
    if not complete:
        raise Undecided(_INCOMPLETE_LINES.format(value=tex(first)))
    return "plausible", (
        f"Per les rectes provades el límit és ${tex(first)}$; el verificador no ha pogut fer el càlcul per a $m$ qualsevol."
    )


def _check_jumps(g: sp.Expr, inner_var: sp.Symbol, outer_var: sp.Symbol) -> None:
    """The inner limit is computed for a generic value of the outer variable, and it may not exist where a sign(u) or a
    floor(u) jumps: Undecided unless there is no such value near 0."""
    for jump in g.atoms(sp.sign, sp.floor):
        settled = limit(jump.args[0], inner_var)  # type: ignore[arg-type]
        u = settled.value
        if settled.towards is not None or (u is not None and outer_var not in u.free_symbols):
            continue
        if u is None or not all(_never_jumps(jump.func, u.subs(outer_var, s * outer_var), outer_var) for s in (1, -1)):
            raise Undecided(
                f"El verificador no pot decidir on fa salts ${sp.latex(jump)}$ a prop dels eixos, i no pot calcular els "
                "límits iterats."
            )


def _never_jumps(function: type[sp.Basic], u: sp.Expr, var: sp.Symbol) -> bool:
    """sign(u), or floor(u), is constant for small var > 0."""
    if function is sp.sign:
        return sign_near_zero(u, var) is not None
    settled = limit(u, var, "+").value
    if settled is None or not settled.is_real:
        return False
    return settled.is_integer is False or sign_near_zero(u - sp.floor(settled), var) in (1, -1)


def _iterated(ctx: Ctx) -> list[Limit]:
    """Along x last, then along y last."""
    results: list[Limit] = []
    for inner_var, outer_var, label in ((Y, X, "\\lim_{x\\to0}\\lim_{y\\to0}"), (X, Y, "\\lim_{y\\to0}\\lim_{x\\to0}")):
        _check_jumps(ctx.g, inner_var, outer_var)
        inner = limit(ctx.g, inner_var)  # the other variable is a generic (nonzero) parameter
        outer = limit(inner.value, outer_var) if inner.exists is True and inner.value is not None else inner
        ctx.log(f"{label} f = {describe(outer)}")
        results.append(outer)
    return results


def iterated(ctx: Ctx, equal: bool) -> tuple[VerdictStatus, str]:
    """Both iterated limits exist, and they are equal (or different)."""
    results = _iterated(ctx)
    if any(r.exists is False for r in results):
        return "falla", "Algun dels límits iterats no existeix."
    if any(r.exists is None or r.value is None for r in results):
        raise Undecided("El verificador no ha pogut calcular els límits iterats.")
    a, b = results[0].value, results[1].value
    assert a is not None and b is not None
    same = compare(a, b)
    if same is None:
        raise Undecided("El verificador no pot comparar els dos límits iterats.")
    if same:
        detail = f"Els dos límits iterats valen ${tex(a)}$."
    else:
        detail = f"Els límits iterats són diferents: ${tex(a)}$ i ${tex(b)}$."
    return ("ok" if same == equal else "falla"), detail


def iterated_missing(ctx: Ctx) -> tuple[VerdictStatus, str]:
    results = _iterated(ctx)
    if any(r.exists is False for r in results):
        return "ok", "Algun dels límits iterats no existeix."
    if any(r.exists is None for r in results):
        raise Undecided("El verificador no ha pogut calcular els límits iterats.")
    return "falla", "Els dos límits iterats existeixen."


_INCOMPLETE_LINES = (
    "Per les rectes provades el límit és ${value}$, però $f$ sobre $y=mx$ no és d'un tipus on el verificador pugui trobar "
    "totes les pendents especials, i no es pot garantir per a tota $m$. Si hi ha una recta sospitosa, dona-la com a "
    "camí en un altre certificat."
)


def _line_label(m: sp.Expr) -> str:
    named: dict[sp.Expr, str] = {sp.Integer(0): "y=0", sp.Integer(1): "y=x", sp.Integer(-1): "y=-x"}
    return named.get(m, f"y={sp.latex(m)}\\,x")
