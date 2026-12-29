"""Which challenges of "Contraexemples" are already solved in what a student reads elsewhere: the checker runs every
function that a quiz, a document of "Troba l'error", an exercise or another challenge defines. «I ara?» leaves those
challenges out after it (core/connections). No model, no network.

Writes backend/contraexemples/ja_resolts.json. After changing a sheet, a proof, a challenge or a file of
backend/generats/ (it only decides the new functions):

    uv run python scripts/find_shown_solutions.py

After changing the checker (core/counterexamples/domain/services/deciders), all of them again, some twenty minutes:

    uv run python scripts/find_shown_solutions.py --tot
"""

import argparse
import asyncio
import itertools
import json
import re
from collections.abc import Iterable, Iterator, Mapping

import sympy as sp
from sympy.core.function import AppliedUndef

from core.connections.domain.services.text_hash import text_hash
from core.counterexamples.domain.entities.spec import Spec
from core.counterexamples.domain.services.deciders import check_property
from core.counterexamples.domain.values.properties import PROPERTIES, PropertyKind
from core.counterexamples.domain.values.submission import Certificate, Direction, Path, PropertyCheck
from core.counterexamples.infra.yaml_spec_source import YamlSpecSource
from core.course.infra.yaml_course_source import YamlCourseSource
from core.proofs.infra.yaml_proof_source import YamlProofSource
from core.shared.math.infra.sympy_pool import SympyCheckPool
from core.shared.math.latex_cas.extraction import formulas
from core.shared.math.latex_cas.parser import parse
from core.shared.math.latex_cas.sides import sides
from settings import BACKEND_DIR

CHALLENGES = BACKEND_DIR / "contraexemples" / "reptes.yaml"
OUTPUT = BACKEND_DIR / "contraexemples" / "ja_resolts.json"
SECONDS = 240.0  # for one function against every challenge

_NAMED = re.compile(r"^\s*(?:[A-Za-z]|\\[A-Za-z]+)(?:_\{?\w+\}?)?\s*(?:\(\s*x\s*,\s*y\s*\))?\s*:?=")  # f(x,y)=, \Phi=
_CASES = re.compile(r"\\begin\{cases\}(.*?)\\end\{cases\}", re.DOTALL)
# What a student would try: the lines, the parabolas and cubics the examples of the course use, and simple bounds.
_CURVES = [("t", "0"), ("0", "t"), ("t", "t"), ("t", "-t"), ("t", "t**2"), ("t**2", "t"), ("t", "t**3"), ("t**3", "t")]
_PATHS = [Path(x=x, y=y) for x, y in _CURVES]
_NEAR, _APART = sp.Rational(1, 10**4), 0.05
_BOUNDS = ["r", "2*r", "r**2", "sqrt(r)", "r+r**2"]
_DIRECTIONS = [Direction(u="1", w="1"), Direction(u="1", w="-1"), Direction(u="1", w="2")]


def _of_x_and_y(expression: sp.Expr) -> bool:
    """And of nothing else: not «g(2x+3y)», of an abstract g."""
    names = {str(v) for v in expression.free_symbols}
    return bool(names) and names <= {"x", "y"} and not expression.atoms(AppliedUndef)


def definitions(texts: Iterable[str]) -> list[str]:
    """The formulas that give a function, as they are written: what this script reads of the texts."""
    return [formula for text in texts for formula in formulas(text) if _NAMED.match(formula)]


def functions(texts: Iterable[str]) -> set[str]:
    """The functions of x and y that the texts define, in sympy's syntax."""
    found = set()
    for formula in definitions(texts):
        pieces = [line.split("&")[0] for body in _CASES.findall(formula) for line in body.split(r"\\")]
        for side in pieces or sides(formula, values_only=True):
            expression = parse(side)
            if isinstance(expression, sp.Expr) and _of_x_and_y(expression):
                found.add(str(expression))
    return found


def _at(function: sp.Expr, x: sp.Basic, y: sp.Basic) -> sp.Basic:
    return function.subs({v: x if str(v) == "x" else y for v in function.free_symbols})


def _smooth(function: sp.Expr) -> bool:
    """At the origin, seen in how it is written: polynomials, exponentials, sines and quotients that do not vanish."""
    if function.has(sp.Abs, sp.sign, sp.zoo, sp.nan):
        return False
    delicate = [p.base for p in function.atoms(sp.Pow) if not (p.exp.is_integer and p.exp.is_nonnegative)]
    delicate += [log.args[0] for log in function.atoms(sp.log)]
    return all(not e.free_symbols or bool(_at(e, sp.Integer(0), sp.Integer(0)).is_positive) for e in delicate)


def _apart(function: sp.Expr, one: Path, other: Path | None = None) -> bool:
    """Whether near the origin the function goes to different values along the two paths, or along one to other than 0."""

    def near(path: Path | None) -> complex:
        if path is None:
            return 0
        t = sp.Symbol("t")
        return complex(sp.N(_at(function, sp.sympify(path.x).subs(t, _NEAR), sp.sympify(path.y).subs(t, _NEAR))))

    try:
        return not abs(near(one) - near(other)) < _APART
    except (TypeError, ValueError):
        return True  # it is not defined there: the checker says


def _certificates(kind: PropertyKind, function: sp.Expr) -> Iterator[Certificate]:
    match PROPERTIES[kind].certificate:
        case "cap":
            yield Certificate()
        case "fita":
            yield from (Certificate(bound=b) for b in _BOUNDS)
        case "direccio":
            yield from (Certificate(direction=d) for d in _DIRECTIONS)
        case "parcial_cami":
            yield from (Certificate(partial=p, paths=[q]) for p in ("x", "y") for q in _PATHS)
        case "camins" if kind != "no_extrem_lliure":  # without a limit, or not continuous
            yield from (Certificate(paths=[p]) for p in _PATHS if _apart(function, p))
            yield from (
                Certificate(paths=[p, q]) for p, q in itertools.combinations(_PATHS, 2) if _apart(function, p, q)
            )
        case "camins" | "camins_opcionals":
            yield Certificate()
            yield from (Certificate(paths=[p]) for p in _PATHS)
            yield Certificate(paths=_PATHS[:2])


def solved_by(job: tuple[str, list[Spec]]) -> list[str]:
    """The challenges that the function solves with f(0,0) = 0. Runs in a worker process."""
    function, challenges = job
    expression = sp.sympify(function)
    assert isinstance(expression, sp.Expr)
    holds: dict[PropertyKind, bool] = {}

    def has(kind: PropertyKind) -> bool:
        if kind not in holds:
            checks = (
                PropertyCheck(kind=kind, function=function, origin_value="0", certificate=c)
                for c in _certificates(kind, expression)
            )
            holds[kind] = any(check_property(c).status in ("ok", "plausible") for c in checks)
        return holds[kind]

    if _smooth(expression):  # the others ask for something that a smooth function never has
        challenges = [c for c in challenges if "classe_c2" in c.properties]
    # The properties that need no certificate first: they are the cheap ones.
    cheap_first = sorted(PROPERTIES, key=lambda k: PROPERTIES[k].certificate != "cap")
    return [c.id for c in challenges if all(has(k) for k in cheap_first if k in c.properties)]


def _strings(value: object) -> Iterator[str]:
    """Every text of a generated file, but the record of its verification, that nobody reads on a page."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        yield from (s for k, v in value.items() if k != "verificacio" for s in _strings(v))
    elif isinstance(value, list):
        yield from (s for v in value for s in _strings(v))


def texts(challenges: Iterable[Spec]) -> dict[str, list[str]]:
    """{what a student finishes: the texts it shows}."""
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    shown: dict[str, list[str]] = {}
    for ex in course.exercises.values():
        shown[ex.id] = [ex.statement_md(), ex.result.value, *(f"{s.idea}\n{s.detail}" for s in ex.steps)]
    for path in sorted((BACKEND_DIR / "generats").rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if path.parts[-4] == "afirmacions":
            shown[data["id"]] = list(_strings(data))
        elif data.get("format") == "per_parts":  # the only layout the page opens
            source = data[
                "exercici"
            ]  # its page also has the statement or, at the end, the result as the notes prove it
            if source in course.exercises:
                own = [course.exercises[source].statement_md()]
            else:
                own = [course.theory[source].statement, course.theory[source].proof]
            shown[data["id"]] = [*own, *_strings(data)]
    for proof in YamlProofSource(BACKEND_DIR / "demostracions").load().proofs.values():
        shown[proof.id] = list(_strings(proof.model_dump(mode="json")))
    return shown | {c.id: [f"$f(x,y)={sp.latex(sp.sympify(c.example.function))}$"] for c in challenges}


def challenges_hash(challenges: Iterable[Spec]) -> str:
    """Of what the checker is asked for."""
    return text_hash(*(f"{c.id}: {', '.join(c.properties)}" for c in challenges))


async def decide(everything: list[str], challenges: list[Spec]) -> dict[str, list[str] | None]:
    """The challenges that each function solves; None if the checker did not decide in time."""

    def gave_up(job: tuple[str, list[Spec]], reason: str) -> list[str] | None:
        print(f"{job[0]}: {reason}", flush=True)
        return None

    pool = SympyCheckPool(max_workers=3)
    solved: dict[str, list[str] | None] = {}
    for start in range(0, len(everything), 24):
        batch = everything[start : start + 24]
        results = await pool.map(solved_by, [(f, challenges) for f in batch], gave_up, SECONDS)
        solved.update(zip(batch, results, strict=True))
        print(f"{start + len(batch)} of {len(everything)} functions", flush=True)
    pool.close()
    return solved


def main(again: bool) -> None:
    challenges = list(YamlSpecSource(CHALLENGES).load().specs.values())
    asked = challenges_hash(challenges)
    old = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    known = old["funcions"] if not again and old.get("reptes") == asked else {}
    shown = texts(challenges)
    found = {source: sorted(functions(ts)) for source, ts in shown.items()}
    everything = sorted({f for fs in found.values() for f in fs})
    solved = known | asyncio.run(decide([f for f in everything if known.get(f) is None], challenges))

    def lines(entries: Mapping[str, object]) -> str:
        """One entry per line, so that a diff says which ones changed."""
        return "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(entries.items())) + "\n}"

    decided = lines({f: solved[f] for f in everything})
    by_source = lines({source: [text_hash(*definitions(ts)), *found[source]] for source, ts in shown.items()})
    text = f'{{"reptes": {json.dumps(asked)},\n"funcions": {decided},\n"fonts": {by_source}}}\n'
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print("Not decided:", *(f for f in everything if solved[f] is None), sep="\n  ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--tot", action="store_true", help="also the functions already decided: the checker has changed"
    )
    main(parser.parse_args().tot)
