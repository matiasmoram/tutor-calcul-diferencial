"""Where a formula, as typed, has to be a real number: under an even root, in a logarithm, in an arcsine."""

import sympy as sp

from core.counterexamples.domain.services.deciders.context import computed


def must_not_be_negative(e: sp.Basic) -> list[sp.Expr]:
    """What cannot be negative for the last operation of e to give a real number, whatever is inside it."""
    if isinstance(e, sp.Pow):
        exponent = computed(e.exp)
        return [] if isinstance(exponent, sp.Rational) and exponent.q % 2 else [computed(e.base)]
    if isinstance(e, sp.log):
        return [computed(e.args[0])]
    if isinstance(e, (sp.asin, sp.acos)):
        return [1 - computed(e.args[0]) ** 2]
    return []
