"""The limit properties: along paths, along every line through the origin, the iterated limits."""

from itertools import chain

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
from core.counterexamples.domain.services.deciders.corners import check_every_small_value
from core.counterexamples.domain.services.deciders.directions import generic_limit, path_slopes, slopes_to_try
from core.counterexamples.domain.services.deciders.one_variable import SMALL, Limit, compare, joined, limit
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
        found.append((i, lim.value))
        if against_value:
            same = compare(lim.value, ctx.c)
            if same is False:
                return "ok", f"Pel camí {i} el límit és ${tex(lim.value)} \\ne f(0,0) = {tex(ctx.c)}$."
            unknown = unknown or same is None
    if len(found) == 2 and not against_value:
        same = compare(found[0][1], found[1][1])
        if same is False:
            return "ok", f"Els dos camins donen límits diferents: ${tex(found[0][1])}$ i ${tex(found[1][1])}$."
        unknown = same is None
    if unknown:
        raise Undecided("El verificador no ha pogut calcular, o comparar, el límit per algun camí.")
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


def lines_agree(ctx: Ctx, at_value: bool) -> tuple[VerdictStatus, str]:
    """The same limit along every line through the origin; with `at_value`, that limit is f(0,0)."""
    try:
        status, detail, common = _lines_agree(ctx)
    except _LineWithoutLimit as e:
        return "falla", str(e)
    if status != "ok" or not at_value:
        return status, detail
    same = compare(common, ctx.c)
    if same is None:
        raise Undecided("El verificador no pot comparar el límit per les rectes amb $f(0,0)$.")
    if not same:
        return "falla", f"El límit per les rectes és ${tex(common)}$, però $f(0,0) = {tex(ctx.c)}$."
    return status, detail


def _lines_agree(ctx: Ctx) -> tuple[VerdictStatus, str, sp.Expr]:
    """The limit along x = 0 comes with the verdict."""
    vertical = limit(at(ctx.g, 0, H), H)
    ctx.log(f"\\text{{Recta }} x=0: {describe(vertical)}")
    first = _value(vertical, "x=0")
    slopes, complete = slopes_to_try(at(ctx.g, H, M * H))
    generic = generic_limit(at(ctx.g, H, M * H))
    # With every special slope known and a limit for the generic one, the other fixed lines add nothing.
    known = complete and generic.exists is True
    # Every fixed line has to have its limit before any two are compared.
    fixed = [(_line_label(m), _along(ctx, m, _line_label(m))) for m in (SLOPES[:3] if known else SLOPES)]
    special = ((f"y={sp.latex(m)}\\,x", m) for m in dict.fromkeys([*slopes, *path_slopes(ctx)]))
    comparable = True
    for label, value in chain(fixed, ((label, _along(ctx, m, label)) for label, m in special)):
        same = compare(value, first)
        if same is False:
            return *_different(first, label, value), first
        comparable = comparable and same is True
    shown = Limit(generic.exists, generic.value.subs(M, sp.Symbol("m"))) if generic.value is not None else generic
    ctx.log(f"\\text{{Recta }} y=mx: {describe(shown)}")
    if generic.exists is True and generic.value is not None:
        same = compare(generic.value, first)
        if same is False:
            return "falla", f"Per la recta $y=mx$ el límit és ${tex(generic.value)}$: depèn de $m$.", first
        # "ok" only when every slope where sympy's generic answer could change has been tried.
        if same is True and complete and comparable:
            return "ok", f"Per totes les rectes el límit és ${tex(first)}$.", first
    if not complete:
        raise Undecided(_INCOMPLETE_LINES.format(value=tex(first)))
    raise Undecided(
        f"Per les rectes provades el límit és ${tex(first)}$, però el verificador no ha pogut fer el càlcul per a $m$ "
        "qualsevol."
    )


def _iterated(ctx: Ctx) -> list[Limit]:
    """Along x last, then along y last."""
    results: list[Limit] = []
    for inner_var, outer_var, label in ((Y, X, "\\lim_{x\\to0}\\lim_{y\\to0}"), (X, Y, "\\lim_{y\\to0}\\lim_{x\\to0}")):
        check_every_small_value(ctx.g, inner_var, outer_var, (sp.sign, sp.floor))
        outer = joined([_inner_then_outer(ctx.g, inner_var, outer_var, s) for s in (1, -1)])
        ctx.log(f"{label} f = {describe(outer)}")
        results.append(outer)
    return results


def _inner_then_outer(g: sp.Expr, inner_var: sp.Symbol, outer_var: sp.Symbol, side: int) -> Limit:
    inner = limit(g.subs(outer_var, side * SMALL), inner_var)
    return limit(inner.value, SMALL, "+") if inner.value is not None else inner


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
