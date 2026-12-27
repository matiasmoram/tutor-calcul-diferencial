"""The files of the knowledge graph (`backend/graf/`): the vocabulary, edited by hand; the proposals of a model; and
the graph itself, written by `scripts/build_graph.py` because reading it from the texts takes seconds."""

import json
from pathlib import Path

import yaml

from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.entities.notion import Notion
from core.course.domain.entities.practice_notion import PracticeNotion
from core.course.domain.values.edge import Edge

NOTIONS_FILE = "nocions.yaml"
PROPOSALS_FILE = "propostes.yaml"
GRAPH_FILE = "graf.json"
_NOTION_KEYS = {
    "item": "item_id", "nom": "name", "text": "words", "formules": "formulas", "des_de": "since", "fins": "until",
}  # fmt: skip


def load_notions(path: Path) -> list[Notion]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [
        Notion.model_validate({_NOTION_KEYS[k]: v for k, v in raw.items()} | {"kind": kind})
        for section, kind in (("nocions", "notion"), ("resultats", "result"))
        for raw in data[section]
    ]


def load_groups(path: Path) -> list[PracticeNotion]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))["grups"]
    return [PracticeNotion(id=g["id"], name=g["nom"], items=g["items"]) for g in data]


def load_proposals(path: Path) -> list[Edge]:
    return [
        Edge(source=p["item"], target=p["resultat"], layer="proposada", part="demostracio", evidence=p["motiu"])
        for p in yaml.safe_load(path.read_text(encoding="utf-8"))["propostes"]
    ]


def dump_graph(graph: KnowledgeGraph) -> str:
    """JSON with one node per line, so that a diff says which nodes changed: `{node: {layer: {part: {needed: words}}}}`."""
    nodes: dict[str, dict[str, dict[str, dict[str, str]]]] = {}
    for e in graph.edges:
        nodes.setdefault(e.source, {}).setdefault(e.layer, {}).setdefault(e.part, {})[e.target] = e.evidence
    lines = [f"{json.dumps(n)}: {json.dumps(needs, ensure_ascii=False)}" for n, needs in nodes.items()]
    return "{\n" + ",\n".join(lines) + "\n}\n"


def load_graph(path: Path) -> KnowledgeGraph:
    data = json.loads(path.read_text(encoding="utf-8"))
    return KnowledgeGraph.model_validate(
        {
            "edges": [
                {"source": node, "target": target, "layer": layer, "part": part, "evidence": words}
                for node, layers in data.items()
                for layer, parts in layers.items()
                for part, targets in parts.items()
                for target, words in targets.items()
            ]
        }
    )
