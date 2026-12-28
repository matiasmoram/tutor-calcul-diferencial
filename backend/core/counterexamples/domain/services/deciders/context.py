"""What every decider works on: the parsed f and f(0,0), the certificate, the computations shown to the student,
and the outcomes that end a decision early."""

from dataclasses import dataclass, field

import sympy as sp

from core.counterexamples.domain.services.deciders.numeric import value_at
from core.counterexamples.domain.services.deciders.one_variable import Limit, limit
from core.counterexamples.domain.values.submission import Certificate, Path
from core.shared.math.sizes import OutOfRange, check_sizes
from core.shared.math.sympy_checks import SYMBOLS, InvalidExpression, parse

X, Y, T, R = SYMBOLS["x"], SYMBOLS["y"], SYMBOLS["t"], SYMBOLS["r"]
H = sp.Dummy("h", real=True)
K = sp.Dummy("k", real=True, nonzero=True)
HK = sp.Dummy("h", real=True, nonzero=True)
A, B = sp.Dummy("a", real=True), sp.Dummy("b", real=True)
M = sp.Dummy("m", real=True)
THETA = sp.Dummy("theta", real=True)


MISSING_CERTIFICATE = "Falta el certificat: omple els camps d'aquesta propietat."


class Undecided(Exception):
    pass


class BadCertificate(Exception):
    """The certificate is unusable or proves nothing: the property is not decided ("indeterminat")."""


class BadFunction(Exception):
    """f does not have the property, whatever the certificate: "falla"."""


class InvalidFunction(BadFunction):
    """f itself is not a valid answer (undefined off the origin, f(0,0) not a real number): no property of it is judged."""


def at(g: sp.Expr, px: sp.Expr | int, py: sp.Expr | int) -> sp.Expr:
    out = g.subs({X: px, Y: py}, simultaneous=True)
    assert isinstance(out, sp.Expr)
    return out


def tex(e: sp.Expr | None) -> str:
    return "?" if e is None else sp.latex(e)


def describe(lim: Limit) -> str:
    if lim.exists is True:
        return tex(lim.value)
    return "\\text{no existeix}" if lim.exists is False else "\\text{?}"


@dataclass
class Ctx:
    g: sp.Expr
    c: sp.Expr
    cert: Certificate
    lines: list[str]
    context_paths: list[Path] = field(default_factory=list)  # every path of the submission, for cross-checks

    def log(self, line: str) -> None:
        self.lines.append(line)

    def partial(self, var: str) -> Limit:
        quotient = (at(self.g, H, 0) - self.c) / H if var == "x" else (at(self.g, 0, H) - self.c) / H
        lim = limit(quotient, H)
        self.log(f"\\partial_{var} f(0,0) = {describe(lim)}")
        return lim

    def directional(self, u: sp.Expr, w: sp.Expr) -> Limit:
        return limit((at(self.g, H * u, H * w) - self.c) / H, H)

    def along(self, expr: sp.Expr, px: sp.Expr, py: sp.Expr, i: int, what: str = "f") -> Limit:
        on_path = at(expr, px, py)
        # A path through a hole of f (a zero of a denominator, a log of a negative) proves nothing about the limit.
        for k in (2, 3, 4, 5, 7):
            if value_at(on_path, {T: sp.Rational(1, 10**k)}) is None:
                raise BadCertificate(
                    f"No s'ha pogut calcular ${what}$ sobre el camí {i} (a $t=10^{{-{k}}}$): potser no hi està definida."
                )
        lim = limit(on_path, T, "+")
        self.log(f"\\text{{Camí {i}: }}\\lim_{{t\\to0^+}} {what}({sp.latex(px)}, {sp.latex(py)}) = {describe(lim)}")
        return lim


def parse_expression(text: str, allowed: set[str], what: str) -> sp.Expr:
    return parse_both(text, allowed, what)[0]


def parse_both(text: str, allowed: set[str], what: str) -> tuple[sp.Expr, sp.Expr]:
    """The expression, and the formula as it was typed, before sympy simplifies it: there x*y/y has its denominator."""
    try:
        typed = parse(text, evaluate=False, exact_decimals=True)
        check_sizes(typed)
        expr = computed(typed)
    except (InvalidExpression, OutOfRange) as e:
        raise BadCertificate(f"{what}: {e}.") from e
    if any(str(s) not in allowed for s in expr.free_symbols):
        raise BadCertificate(f"{what}: variable no permesa.")
    return expr, typed


def computed(typed: sp.Basic) -> sp.Expr:
    """An unevaluated formula as sympy computes it, from the inside out, with b**(p/q) for q odd as the real root: what a
    student means by (x*y)**(1/3), where sympy's is the complex principal root for b < 0. Same form as cbrt. One power at
    a time: sympy reads (x**(2/3))**(3/2) as x, and it is |x|."""
    if not typed.args:
        value = typed
    else:
        args = [computed(a) for a in typed.args]
        value = _power(*args) if isinstance(typed, sp.Pow) else typed.func(*args)
    if not isinstance(value, sp.Expr):
        raise InvalidExpression(f"no s'ha pogut interpretar «{typed}»")
    return value


def _power(base: sp.Expr, exponent: sp.Expr) -> sp.Expr:
    if not isinstance(exponent, sp.Rational) or exponent.is_Integer or exponent.q % 2 == 0 or base.is_nonnegative:
        return sp.Pow(base, exponent)
    magnitude = sp.Pow(sp.Abs(base), exponent)
    return sp.sign(base) * magnitude if exponent.p % 2 else magnitude
