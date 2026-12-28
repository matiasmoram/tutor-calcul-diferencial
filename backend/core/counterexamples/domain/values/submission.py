"""What the student submits: f off the origin, f(0,0), and a certificate for each property that needs one.

Expressions are sympy syntax from untrusted input. They are parsed here with the shared whitelisted parser so that
a typo comes back at once as a 422 with the reason, before any worker process is involved.
"""

import re
from collections.abc import Mapping
from typing import Literal

import sympy as sp
from pydantic import BaseModel, ConfigDict, Field

from core.counterexamples.domain.exceptions import InvalidSubmissionException
from core.counterexamples.domain.values.properties import PROPERTIES, PropertyKind
from core.shared.domain.contract import catalan_alias
from core.shared.math.sizes import OutOfRange, check_sizes
from core.shared.math.sympy_checks import InvalidExpression, parse

MAX_PATHS = 2


class Path(BaseModel):
    """(x(t), y(t)) -> (0,0) as t -> 0+."""

    x: str
    y: str

    @property
    def is_blank(self) -> bool:
        return not self.x.strip() and not self.y.strip()


class Direction(BaseModel):
    u: str
    w: str


class Certificate(BaseModel):
    model_config = ConfigDict(serialize_by_alias=True)

    paths: list[Path] = Field(
        default_factory=list, validation_alias=catalan_alias("camins", "paths"), serialization_alias="camins"
    )
    bound: str = Field(default="", validation_alias=catalan_alias("fita", "bound"), serialization_alias="fita")
    direction: Direction | None = Field(
        default=None, validation_alias=catalan_alias("direccio", "direction"), serialization_alias="direccio"
    )
    partial: Literal["x", "y"] | None = Field(
        default=None, validation_alias=catalan_alias("parcial", "partial"), serialization_alias="parcial"
    )

    @property
    def given_paths(self) -> list[tuple[int, Path]]:
        """Each with its number in the form, where the first one may be blank and the second one not."""
        return [(i, p) for i, p in enumerate(self.paths, 1) if not p.is_blank]


class Submission(BaseModel):
    model_config = ConfigDict(serialize_by_alias=True)

    function: str = Field(validation_alias=catalan_alias("funcio", "function"), serialization_alias="funcio")
    origin_value: str = Field(
        default="0", validation_alias=catalan_alias("valor", "origin_value"), serialization_alias="valor"
    )
    certificates: Mapping[PropertyKind, Certificate] = Field(
        default_factory=dict,
        validation_alias=catalan_alias("certificats", "certificates"),
        serialization_alias="certificats",
    )

    def certificate(self, kind: PropertyKind) -> Certificate:
        return self.certificates.get(kind) or Certificate()


class PropertyCheck(BaseModel):
    """One property to decide for one submission: the unit of work of a sympy worker."""

    kind: PropertyKind
    function: str
    origin_value: str
    certificate: Certificate
    # Every path given anywhere in the submission: a positive property (continuous, differentiable, the same limit
    # on every line) must also hold along them.
    context_paths: list[Path] = Field(default_factory=list)


# exp(exp(exp(1/r^2))) cannot be evaluated near the origin in any reasonable time.
MAX_EXP_DEPTH = 2
_GROWING = (sp.exp, sp.sinh, sp.cosh)


def exp_depth(e: sp.Basic) -> int:
    inner = max((exp_depth(a) for a in e.args), default=0)
    grows = isinstance(e, _GROWING) or (isinstance(e, sp.Pow) and not e.exp.is_number)
    return inner + 1 if grows else inner


# A function of x and y: sympy's own calculus would let the student run limits and derivatives in our workers.
FORBIDDEN_NAMES = frozenset({"diff", "limit"})


def _hint_common_mistakes(text: str, used: set[str], allowed: set[str]) -> None:
    """The usual ways of writing maths that sympy does not read, with the fix instead of a parser error."""
    if "|" in text:
        raise InvalidExpression("per al valor absolut escriu Abs(...), no |...|")
    if m := re.search(r"(?<![A-Za-z_\d.])(\d+(?:\.\d+)?)\s*([A-Za-z(])", text):
        raise InvalidExpression(
            f"la multiplicació ha de ser explícita: {m.group(1)}*{m.group(2)}, no {m.group(1)}{m.group(2)}"
        )
    for name in sorted(used):
        if len(name) > 1 and set(name) <= (allowed | {"x", "y"}):
            raise InvalidExpression(f"«{name}» no és un nom; vols dir {'*'.join(name)}?")
    if "oo" in used or "zoo" in used:
        raise InvalidExpression("ha de ser finit")


def _read(text: str, allowed: set[str]) -> None:
    """Reads the expression without evaluating it: this runs on the event loop, outside any worker deadline."""
    used = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", text))
    _hint_common_mistakes(text, used, allowed)
    if used & FORBIDDEN_NAMES:
        raise InvalidExpression(f"no es pot fer servir {', '.join(sorted(used & FORBIDDEN_NAMES))}")
    expr = parse(text, evaluate=False)
    if exp_depth(expr) > MAX_EXP_DEPTH:
        raise InvalidExpression(f"massa exponencials niades (com a molt {MAX_EXP_DEPTH})")
    check_sizes(expr)
    if extra := sorted(str(s) for s in expr.free_symbols if str(s) not in allowed):
        only = f"només de {', '.join(sorted(allowed))}" if allowed else "ha de ser un nombre"
        raise InvalidExpression(f"no pot dependre de {', '.join(extra)} ({only})")


def _expression(text: str, what: str, allowed: set[str], field: str) -> None:
    try:
        _read(text, allowed)
    except (InvalidExpression, OutOfRange) as e:
        raise InvalidSubmissionException(f"{what}: {e}", field) from e


def validate_submission(submission: Submission, properties: list[PropertyKind]) -> None:
    """Raises `InvalidSubmissionException` on the first expression that cannot be read or uses a wrong variable, with the
    field it is in: "funcio", "valor", "continua.fita", "discontinua.0.x" (the names of the contract)."""
    _expression(submission.function, "La funció", {"x", "y"}, "funcio")
    _expression(submission.origin_value, "El valor a l'origen", set(), "valor")
    for kind in properties:
        cert = submission.certificate(kind)
        if len(cert.paths) > MAX_PATHS:
            raise InvalidSubmissionException(f"Com a molt {MAX_PATHS} camins per propietat", f"{kind}.camins")
        for i, path in cert.given_paths:
            _expression(path.x, f"Camí {i}, x(t)", {"t"}, f"{kind}.{i - 1}.x")
            _expression(path.y, f"Camí {i}, y(t)", {"t"}, f"{kind}.{i - 1}.y")
        if cert.bound.strip():
            _expression(cert.bound, "La fita", {"r"}, f"{kind}.fita")
        if cert.direction is not None:
            _expression(cert.direction.u, "La direcció (primera component)", set(), f"{kind}.u")
            _expression(cert.direction.w, "La direcció (segona component)", set(), f"{kind}.w")
        if PROPERTIES[kind].certificate == "parcial_cami" and cert.partial is None and cert.given_paths:
            raise InvalidSubmissionException("Tria quina derivada parcial no és contínua", f"{kind}.parcial")


def property_checks(submission: Submission, properties: list[PropertyKind]) -> list[PropertyCheck]:
    """What to decide for a submission, one check per property. A certificate for any other property is left out: it has
    not been validated."""
    paths = [path for kind in properties for _, path in submission.certificate(kind).given_paths]
    return [
        PropertyCheck(
            kind=kind,
            function=submission.function,
            origin_value=submission.origin_value,
            certificate=submission.certificate(kind),
            context_paths=paths,
        )
        for kind in properties
    ]
