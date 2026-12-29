r"""Numbers as a Catalan reader writes them, in LaTeX: 0{,}5 and 3\cdot10^{-7}."""

from decimal import Decimal

import sympy as sp

_WRITTEN_OUT = range(-3, 6)  # powers of ten


def decimal(value: sp.Expr | float, digits: int = 3) -> str:
    mantissa, power = f"{Decimal(str(sp.N(value, 15))):.{digits - 1}e}".split("e")
    exponent = int(power)
    if exponent in _WRITTEN_OUT:
        return _with_comma(Decimal(mantissa).scaleb(exponent))
    factor = _with_comma(Decimal(mantissa))
    ten = f"10^{{{exponent}}}"
    return factor.replace("1", ten) if factor in ("1", "-1") else f"{factor}\\cdot{ten}"


def shown_point(x: sp.Expr | float, y: sp.Expr | float) -> str:
    return f"({decimal(x)},\\ {decimal(y)})"


def _with_comma(value: Decimal) -> str:
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".").replace(".", "{,}") if "." in text else text
