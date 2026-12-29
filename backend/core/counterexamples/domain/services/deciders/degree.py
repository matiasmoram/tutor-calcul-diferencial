"""The degree of an expression as a quotient of polynomials, bounded without expanding it."""

import math

import sympy as sp

MAX_EXPANDED_DEGREE = 130


def expanded_degree(e: sp.Basic) -> int:
    """A bound for the degree of e written as a quotient of polynomials: (x+y+1)^1000 has half a million terms."""
    if isinstance(e, sp.Add):
        return sum(expanded_degree(a) for a in e.args if a.has(sp.Pow) and _divides(a)) + max(
            map(expanded_degree, e.args)
        )
    if isinstance(e, sp.Mul):
        return sum(map(expanded_degree, e.args))
    if isinstance(e, sp.Pow) and isinstance(e.exp, sp.Rational):
        return math.ceil(abs(e.exp) * expanded_degree(e.base))
    return 1 if e.free_symbols else 0


def _divides(e: sp.Basic) -> bool:
    return any(p.exp.is_negative for p in e.atoms(sp.Pow))
