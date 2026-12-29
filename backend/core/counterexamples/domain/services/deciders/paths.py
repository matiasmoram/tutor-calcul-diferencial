"""The student's paths: read, and checked to be curves of the plane that reach the origin without staying at it."""

from collections.abc import Iterator

import sympy as sp

from core.counterexamples.domain.services.deciders.context import BadCertificate, Ctx, T, parse_both
from core.counterexamples.domain.services.deciders.numeric import value_at
from core.counterexamples.domain.services.deciders.one_variable import compare, limit, sign_near_zero
from core.counterexamples.domain.services.deciders.real import must_not_be_negative
from core.counterexamples.domain.services.deciders.signs import never_negative
from core.counterexamples.domain.values.submission import Path

_CLOSE = tuple(sp.Rational(1, 7 * 10**k) for k in (12, 60))


def paths(ctx: Ctx) -> Iterator[tuple[int, sp.Expr, sp.Expr]]:
    for i, p in ctx.cert.given_paths:
        px, py = parse_path(p, i)
        yield i, px, py


def readable_paths(ctx: Ctx) -> Iterator[tuple[sp.Expr, sp.Expr]]:
    """Every path of the submission that is one, whatever property it was given for."""
    for i, p in enumerate(ctx.context_paths, 1):
        try:
            yield parse_path(p, i)
        except BadCertificate:
            continue


def parse_path(p: Path, i: int) -> tuple[sp.Expr, sp.Expr]:
    px, py = _component(p.x, i), _component(p.y, i)
    if _stays_at_the_origin(px, py):
        raise BadCertificate(f"El camí {i} es queda a l'origen: ha de ser un camí diferent de $(0,0)$.")
    return px, py


def _component(text: str, i: int) -> sp.Expr:
    component, typed = parse_both(text, {"t"}, f"Camí {i}")
    for part in sp.preorder_traversal(typed):
        for radicand in must_not_be_negative(part):
            if never_negative(radicand):
                continue
            sign = sign_near_zero(radicand, T)
            if sign == -1:
                raise BadCertificate(
                    f"El camí {i} no és al pla: ${sp.latex(component)}$ no és un nombre real quan $t>0$ és petit."
                )
            if sign is None:
                raise BadCertificate(
                    f"No s'ha pogut comprovar que ${sp.latex(component)}$ (camí {i}) sigui un nombre real per a tot $t>0$ "
                    "petit. Escriu el camí d'una manera més simple."
                )
    lim = limit(component, T, "+")
    tends_to_zero = False if lim.exists is False else None if lim.value is None else compare(lim.value, sp.Integer(0))
    if tends_to_zero is None:
        raise BadCertificate(
            f"No s'ha pogut calcular el límit del camí {i} quan $t\\to0^+$, o comparar-lo amb l'origen."
        )
    if not tends_to_zero:
        raise BadCertificate(f"El camí {i} no tendeix a l'origen quan $t\\to0^+$.")
    return component


def _stays_at_the_origin(px: sp.Expr, py: sp.Expr) -> bool:
    """False only when some point of the path as near t = 0 as wanted is not the origin."""
    return not any(_moves(component) for component in (px, py))


def _moves(component: sp.Expr) -> bool:
    if (sign := sign_near_zero(component, T)) is not None:
        return sign != 0
    # Without jumps or corners it is analytic for small t > 0, and one that is not 0 at a point is not 0 on an interval.
    return not component.has(sp.floor, sp.sign, sp.Abs, sp.Max, sp.Min) and all(
        value_at(component, {T: t}) for t in _CLOSE
    )
