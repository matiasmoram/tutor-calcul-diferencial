"""The knowledge graph of the course (docs/graf.md): builds `backend/graf/graf.json` from the notes, the solution
sheets, the vocabulary (`nocions.yaml`) and the proposals (`propostes.yaml`). No model, no network.

Usage: uv run python scripts/build_graph.py            build it (after changing any of those files)
       uv run python scripts/build_graph.py --report   and print what looks wrong or missing in the course
"""

import argparse
import sys
from collections import Counter
from collections.abc import Sequence

from core.course.domain.entities.course import Course
from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.services.graph_builder import build_graph
from core.course.domain.values.edge import Edge
from core.course.infra.graph_files import (
    GRAPH_FILE,
    NOTIONS_FILE,
    PROPOSALS_FILE,
    dump_graph,
    load_notions,
    load_proposals,
)
from core.course.infra.yaml_course_source import YamlCourseSource
from settings import BACKEND_DIR

FOLDER = BACKEND_DIR / "graf"


def build(course: Course) -> KnowledgeGraph:
    return build_graph(course, load_notions(FOLDER / NOTIONS_FILE), load_proposals(FOLDER / PROPOSALS_FILE))


def report(course: Course, graph: KnowledgeGraph) -> None:
    order = {item_id: i for i, item_id in enumerate(course.theory)}
    items = list(course.theory.values())
    text = graph.only(layers=["cita", "usa"])
    sheets = graph.only(layers=["fitxa"], parts=["pas", "fons", "reservada"])

    def named(ids: Sequence[str]) -> str:
        return "".join(f"\n  {i:7s} {course.theory[i].label}: {course.theory[i].name}" for i in ids) or " none"

    def shown(e: Edge) -> str:
        return f"\n  {e.source} -> {e.target}  [{e.layer}, {e.part}] {e.evidence}"

    print("Edges:")
    for (layer, part), n in sorted(Counter((e.layer, e.part) for e in graph.edges).items()):
        print(f"  {layer:10s} {part:12s} {n}")
    forward = [e for e in graph.edges if e.source in order and order.get(e.target, -1) > order[e.source]]
    print(f"Items that need a later one ({len(forward)}):" + "".join(map(shown, forward)))
    print(f"Cycles in the text: {text.cycles() or 'none'}")
    print(f"Cycles counting the proposals: {graph.cycles() or 'none'}")
    print(
        "Items with no edge:" + named([it.id for it in items if not graph.needs(it.id) and not graph.needed_by(it.id)])
    )
    unused = [it.id for it in items if it.number and not graph.needed_by(it.id)]
    print(f"Numbered items that nothing needs ({len(unused)}):" + named(unused))
    results = [it for it in items if it.citable and it.kind not in ("exemple", "nota")]
    behind = graph.everything_behind(
        [*course.exercises, *(f"{e.id}/{s.id}" for e in course.exercises.values() for s in e.steps)]
    )
    silent = [it.id for it in results if not sheets.needed_by(it.id)]
    print(
        f"Definitions and results that no sheet cites ({len(silent)} of {len(results)}; * not even behind another):"
        + "".join(f"\n  {'*' if i not in behind else ' '} {i:7s} {course.theory[i].name}" for i in silent)
    )
    print("Definitions and results that some sheet cites, by topic:")
    for topic in course.topics:
        own = [it for it in results if it.topic == topic.number]
        print(f"  Tema {topic.number}: {sum(it.id not in silent for it in own)} of {len(own)}")


def main(args: argparse.Namespace) -> None:
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    graph = build(course)
    (FOLDER / GRAPH_FILE).write_text(dump_graph(graph), encoding="utf-8", newline="\n")
    print(f"{len(graph.edges)} edges in {FOLDER / GRAPH_FILE}")
    if args.report:
        report(course, graph)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--report", action="store_true")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # the Windows console defaults to cp1252
    main(parser.parse_args())
