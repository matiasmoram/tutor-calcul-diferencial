"""The `proposada` layer of the knowledge graph: results that a proof of the notes uses without naming them.

One call reads each proof next to the results of its topic and the earlier ones, and says which it uses, on which words
and why. Code drops what the text already says (layers `cita` and `usa`) and words that are not in the proof. A second
call that does not know the answer sees those words and five results, and has to pick the same one. Only then the edge is
written, with its reason, to `backend/graf/propostes.yaml`. The items asked for get their new proposals, the others keep
theirs, and what someone moved to `descartades` stays out. Spends real calls.

Usage: uv run python scripts/propose_graph_edges.py [--items T1.26,T2.23]
"""

import argparse
import asyncio
import random
import sys

import yaml
from dotenv import load_dotenv

from core.course.domain.entities.course import Course
from core.course.domain.entities.theory_item import TheoryItem
from core.course.domain.services.graph_builder import build_graph
from core.course.infra.graph_files import NOTIONS_FILE, PROPOSALS_FILE, load_notions
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.llm.client import JsonObject, LLMClient, LLMRequest, Stage
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from settings import BACKEND_DIR, ROOT_DIR, Config

CONCURRENCY = 6
OPTIONS = 5
RESULTS = ("teorema", "proposicio", "lema", "corollari", "observacio", "text")
PROPOSE = """Llegeixes una demostració d'uns apunts de Càlcul Diferencial i dius quins resultats dels apunts fa servir SENSE anomenar-los.

- Un resultat es fa servir quan un pas de la demostració només és vàlid gràcies a ell. No compta que s'hi assembli, que en sigui un cas semblant ni que en parli.
- No hi posis definicions, ni passos que es dedueixen directament d'una definició o que la mateixa demostració prova.
- No hi posis els que la demostració ja anomena pel nom o pel número.
- "cita": les paraules exactes de la demostració on es fa servir, copiades literalment, entre 4 i 30 paraules.
- "motiu": una frase que digui què en treu el pas.
- El més habitual és que n'hi hagi un, dos o cap. Si dubtes, no l'hi posis."""

CHECK = """Llegeixes una demostració d'uns apunts de Càlcul Diferencial i un dels seus passos. Dius quin dels resultats que et donen justifica aquell pas.

- Tria "cap" si el pas es dedueix directament d'una definició, si la mateixa demostració ja el prova o si cap dels resultats no el justifica.
- Tria'n un només si, sense ell, el pas quedaria sense justificar."""


def _schema(properties: JsonObject) -> JsonObject:
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": list(properties)}


def _uses(course: Course, item: TheoryItem) -> list[TheoryItem]:
    return [it for it in course.theory.values() if it.kind in RESULTS and it.topic <= item.topic and it.id != item.id]


async def propose(llm: LLMClient, course: Course, item: TheoryItem, known: set[str]) -> list[dict[str, str]]:
    candidates = [it for it in _uses(course, item) if it.id not in known]
    row = _schema(
        {
            "resultat": {"type": "string", "enum": [it.id for it in candidates]},
            "cita": {"type": "string"},
            "motiu": {"type": "string"},
        }
    )
    request = LLMRequest(
        system=PROPOSE,
        context="<resultats>\n" + "\n\n".join(it.render() for it in candidates) + "\n</resultats>",
        user=f"<demostracio>\n{item.render(with_proof=True)}\n</demostracio>",
        schema=_schema({"usos": {"type": "array", "items": row}}),
    )
    data, _ = await llm.structured(Stage.QUIZ_AUDIT, request)
    rows = data["usos"]
    assert isinstance(rows, list)
    proof = _flat(item.proof)
    return [r for r in rows if _flat(r["cita"]) in proof]


async def confirmed(llm: LLMClient, course: Course, item: TheoryItem, row: dict[str, str]) -> bool:
    rng = random.Random(f"{item.id}{row['resultat']}")
    others = [it for it in _uses(course, item) if it.id != row["resultat"]]
    near = sorted(others, key=lambda it: (abs(it.topic - course.theory[row["resultat"]].topic), rng.random()))
    options = [course.theory[row["resultat"]], *near[: OPTIONS - 1]]
    rng.shuffle(options)
    request = LLMRequest(
        system=CHECK,
        user=f"<demostracio>\n{item.render(with_proof=True)}\n</demostracio>\n\n<pas>\n{row['cita']}\n</pas>\n\n"
        "<resultats>\n" + "\n\n".join(it.render() for it in options) + "\n</resultats>",
        schema=_schema({"resultat": {"type": "string", "enum": [*(it.id for it in options), "cap"]}}),
    )
    data, _ = await llm.structured(Stage.QUIZ_AUDIT, request)
    return data["resultat"] == row["resultat"]


def merged(text: str, asked: set[str], found: list[dict[str, str]], order: list[str]) -> str:
    """The file `text` with the proposals of the items asked for replaced by those found; its comments stay."""
    data = yaml.safe_load(text)
    rejected = {(r["item"], r["resultat"]) for r in data["descartades"]}
    kept = [p for p in data["propostes"] if p["item"] not in asked]
    new = [p for p in found if (p["item"], p["resultat"]) not in rejected]
    data["propostes"] = sorted([*kept, *new], key=lambda p: order.index(p["item"]))
    comments = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
    return comments + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110)


def _flat(text: str) -> str:
    return "".join(text.split())


async def main(args: argparse.Namespace) -> None:
    load_dotenv(ROOT_DIR / ".env")
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    graph = build_graph(course, load_notions(BACKEND_DIR / "graf" / NOTIONS_FILE))
    llm = RetryingLLMClient(make_llm_client(Config()))
    gate = asyncio.Semaphore(CONCURRENCY)
    wanted = set(args.items.split(",")) if args.items else None
    items = [it for it in course.theory.values() if it.proof and (wanted is None or it.id in wanted)]

    async def one(item: TheoryItem) -> list[dict[str, str]]:
        async with gate:
            known = {e.target for e in graph.needs(item.id)}
            rows = await propose(llm, course, item, known)
            kept = [r for r in rows if await confirmed(llm, course, item, r)]
        print(f"{item.id}: {len(kept)} of {len(rows)}", flush=True)
        return [{"item": str(item.id), **{k: " ".join(v.split()) for k, v in r.items()}} for r in kept]

    found = [r for rows in await asyncio.gather(*map(one, items)) for r in rows]
    path = BACKEND_DIR / "graf" / PROPOSALS_FILE
    text = merged(
        path.read_text(encoding="utf-8"), {str(it.id) for it in items}, found, [str(i) for i in course.theory]
    )
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(found)} edges in {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--items", default="", help="comma-separated ids of the notes; every item with a proof if empty"
    )
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # the Windows console defaults to cp1252
    asyncio.run(main(parser.parse_args()))
