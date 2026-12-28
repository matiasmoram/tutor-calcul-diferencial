"""How big the numbers of a formula are, found before sympy evaluates it.

sympy computes 9**999 exactly and sin of it to every digit, so a short text can keep a process busy for hours. Here each
number is a float of fixed precision, computed from the inside out, and a number out of range is refused before a bigger
one is made from it: the work is one float operation per node of the tree, whatever the formula says."""

from typing import Any

import mpmath
import sympy as sp

# exp(-10**32*(x**2+y**2)) hides a discontinuity below every radius the checker samples: the numbers are kept to a range
# where every feature of f is on the scale of the sampling, each one as written and all those of a product or a power
# together.
MAX_CONSTANT = 10**6
MAX_TOGETHER = 10**12
MAX_EXPONENT = 1000

_MP = mpmath.MPContext()
_MP.dps = 60
# sin(1)^2 + cos(1)^2 - 1 is 0, and 1e-60 with 60 digits.
_ZERO = _MP.mpf("1e-45")
_ROUNDING = 1 + _MP.mpf("1e-30")

type _Number = Any  # a float of mpmath, which has no types

_FUNCTIONS = {
    sp.sin: _MP.sin, sp.cos: _MP.cos, sp.tan: _MP.tan, sp.asin: _MP.asin, sp.acos: _MP.acos, sp.atan: _MP.atan,
    sp.sinh: _MP.sinh, sp.cosh: _MP.cosh, sp.tanh: _MP.tanh, sp.exp: _MP.exp, sp.log: _MP.log, sp.Abs: abs,
    sp.sign: _MP.sign, sp.floor: _MP.floor, sp.Max: max, sp.Min: min, sp.Pow: _MP.power,
    sp.Add: lambda *a: _MP.fsum(a), sp.Mul: lambda *a: _MP.fprod(a),
}  # fmt: skip


class OutOfRange(ValueError):
    """A number of the formula is out of range; the message says which one, in Catalan."""


def check_sizes(e: sp.Basic) -> None:
    """Raises `OutOfRange` on a number, or a power, that is too big or too small. `e` may be unevaluated."""
    _measure(e)


def _shown(e: sp.Basic) -> str:
    return f"«{str(e).replace('**', '^')}»"


def _measure(e: sp.Basic) -> tuple[_Number | None, _Number]:
    """The value of e with every variable 0 (None where it has none), and the size of the numbers in it: that of 10^3 x is
    10^3, and that of (10^3 + x)^2, 10^6."""
    if isinstance(e, sp.Symbol):
        return _MP.mpf(0), _MP.mpf(1)
    if isinstance(e, sp.Pow):
        _check_exponent(e)
    parts = [_measure(a) for a in e.args]
    value = _value(e, [v for v, _ in parts])
    size = _size(e, value, [s for _, s in parts])
    if e.is_number and not _within(size, MAX_CONSTANT):
        raise OutOfRange(f"{_shown(e)} és massa gran o massa petit: ha d'estar entre 10⁻⁶ i 10⁶")
    if not _within(size, MAX_TOGETHER):
        raise OutOfRange(f"els nombres de {_shown(e)}, tots junts, són massa grans o massa petits")
    return value, size


def _within(size: _Number, limit: int) -> bool:
    return bool(size * limit >= 1 / _ROUNDING and size <= limit * _ROUNDING)


def _check_exponent(power: sp.Pow) -> None:
    """The exponent of a power, or the product of those of a power of a power."""
    try:
        exponents = _exponents(power)
    except OutOfRange:
        exponents = [_MP.inf]
    if any(n > MAX_EXPONENT for n in exponents):
        raise OutOfRange(f"hi ha una potència massa gran (exponent com a molt {MAX_EXPONENT})")
    if any(0 < n * MAX_EXPONENT < 1 / _ROUNDING for n in exponents):
        raise OutOfRange(f"hi ha un exponent massa petit (com a mínim 1/{MAX_EXPONENT})")


def _exponents(e: sp.Basic) -> list[_Number]:
    if isinstance(e, sp.Mul):
        return [n for a in e.args for n in _exponents(a)]
    if isinstance(e, sp.Pow) and not e.exp.free_symbols:
        value, _ = _measure(e.exp)
        return [n if value is None else n * abs(value) for n in _exponents(e.base)]
    return [_MP.mpf(1)]


def _value(e: sp.Basic, args: list[_Number | None]) -> _Number | None:
    if not e.args:
        value = _atom(e)
    elif None in args or type(e) not in _FUNCTIONS:
        return None
    else:
        try:
            value = _FUNCTIONS[type(e)](*args)
        # 1/0, log(0), the maximum of a complex number
        except (ZeroDivisionError, ValueError, OverflowError, TypeError):
            value = None
    if value is None or not _MP.isfinite(value):
        if e.is_number:
            raise OutOfRange(f"{_shown(e)} no és cap nombre")
        return None
    return value if abs(value) > _ZERO else _MP.mpf(0)


def _atom(e: sp.Basic) -> _Number | None:
    if isinstance(e, sp.Rational):
        return _MP.mpf(e.p) / e.q
    if e in (sp.pi, sp.E):
        return +(_MP.pi if e == sp.pi else _MP.e)
    if e is sp.I:
        return _MP.mpc(0, 1)
    return _MP.mpf(str(e)) if isinstance(e, sp.Float) else None


def _size(e: sp.Basic, value: _Number | None, args: list[_Number]) -> _Number:
    if isinstance(e, sp.Mul):
        return _MP.fprod(args)
    if isinstance(e, sp.Pow) and not e.exp.free_symbols:
        exponent, _ = _measure(e.exp)
        return args[0] if exponent is None else args[0] ** exponent.real
    if isinstance(e, sp.Abs):
        return args[0]
    if value:
        return abs(value)
    return max(args) if isinstance(e, sp.Add) else _MP.mpf(1)
