"""Where a formula with |u|, sign(u), floor(u) or a maximum can be differentiated, and its derivative there."""

from collections.abc import Iterator
from itertools import combinations

import sympy as sp

from core.counterexamples.domain.services.deciders.context import BadCertificate, T, Undecided, at
from core.counterexamples.domain.services.deciders.one_variable import SMALL, limit, sign_near_zero


def derivative(g: sp.Expr, variable: sp.Symbol) -> sp.Expr:
    """dg/dvariable, valid where `check_no_corner` passes: there a floor(u) is constant."""
    frozen = {jump: sp.Dummy(real=True) for jump in g.atoms(sp.floor)}
    slope = sp.diff(g.xreplace(frozen), variable).xreplace({constant: jump for jump, constant in frozen.items()})
    assert isinstance(slope, sp.Expr)
    return slope


def check_no_corner(g: sp.Expr, variable: sp.Symbol, path: tuple[sp.Expr, sp.Expr], i: int) -> None:
    """sympy gives a derivative of |u| where u = 0, and of a maximum where two of its arguments are equal, as if there were
    one: a path that stays on such points proves nothing."""
    for gap in _gaps(g, variable, path):
        side = None if gap is None else sign_near_zero(gap, T)
        if side == 0:
            raise BadCertificate(
                f"Sobre el camí {i} s'anul·la un valor absolut (o una arrel) de $f$, empaten els termes d'un màxim o salta una "
                f"part entera, i allà la fórmula de $\\partial_{variable} f$ no val. Prova un altre camí."
            )
        if side is None:
            raise Undecided(
                f"El verificador no pot assegurar que la fórmula de $\\partial_{variable} f$ valgui sobre el camí {i}: hi ha un "
                "valor absolut, un signe, un màxim o una part entera que no sap estudiar. Prova un camí més simple."
            )


def _gaps(g: sp.Expr, variable: sp.Symbol, path: tuple[sp.Expr, sp.Expr]) -> Iterator[sp.Expr | None]:
    """What has to be nonzero along the path; None for a condition that cannot be written."""
    for e in g.atoms(sp.Abs, sp.sign, sp.Max, sp.Min, sp.floor):
        if not e.has(variable):
            continue
        args = [at(a, *path) for a in e.args if isinstance(a, sp.Expr)]
        if isinstance(e, (sp.Max, sp.Min)):
            yield from (a - b for a, b in combinations(args, 2))
        elif isinstance(e, sp.floor):
            settled = limit(args[0], T, "+").value
            if settled is None or settled.is_integer is not False:
                yield args[0] - settled if settled is not None and settled.is_integer else None
        else:
            yield args[0]


def check_every_small_value(
    g: sp.Expr, inner_var: sp.Symbol, outer_var: sp.Symbol, kinds: tuple[type[sp.Basic], ...]
) -> None:
    """A limit in inner_var is computed for outer_var = +-SMALL, and it may be another one at the values where a corner or
    a jump is crossed: Undecided unless there are none of them near 0."""
    for e in g.atoms(*kinds):
        for side in (1, -1):
            if not all(_same_near_zero(u) for u in _crossings(e.subs(outer_var, side * SMALL), inner_var)):
                raise Undecided(
                    f"El verificador no pot decidir on fa salts o angles ${sp.latex(e)}$ a prop dels eixos, i no pot fer "
                    "el límit en una variable per a cada valor de l'altra."
                )


def _crossings(e: sp.Basic, inner_var: sp.Symbol) -> Iterator[sp.Expr | None]:
    """What must keep its sign, or be 0 always, as SMALL changes; None for what has no limit in the inner variable."""
    args = [a for a in e.args if isinstance(a, sp.Expr)]
    if isinstance(e, sp.Pow):
        args = [] if e.exp.is_Integer else args[:1]
    if isinstance(e, (sp.asin, sp.acos)):
        args = [1 - args[0] ** 2]
    if isinstance(e, (sp.Max, sp.Min)):
        args = [a - b for a, b in combinations(args, 2)]
    for u in args:
        settled = limit(u, inner_var)
        if settled.towards is not None:
            continue
        if settled.value is None or not isinstance(e, sp.floor) or not settled.value.has(SMALL):
            yield settled.value
            continue
        end = limit(settled.value, SMALL, "+").value
        if end is None or end.is_integer is None:
            yield None
        elif end.is_integer:
            yield settled.value - end


def _same_near_zero(u: sp.Expr | None) -> bool:
    return u is not None and (SMALL not in u.free_symbols or sign_near_zero(u, SMALL) is not None)
