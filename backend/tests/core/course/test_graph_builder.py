"""How the graph is read from the text, on the real notes, and the state of the graph that the app ships."""

import pytest

from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.services.graph_builder import TextReader, build_graph
from core.course.infra.graph_files import (
    GRAPH_FILE,
    NOTIONS_FILE,
    PROPOSALS_FILE,
    dump_graph,
    load_graph,
    load_notions,
    load_proposals,
)
from settings import BACKEND_DIR
from tests.fixtures.course import authored_course

FOLDER = BACKEND_DIR / "graf"


@pytest.fixture(scope="module")
def reader() -> TextReader:
    return TextReader(authored_course(), load_notions(FOLDER / NOTIONS_FILE))


@pytest.fixture(scope="module")
def graph() -> KnowledgeGraph:
    return load_graph(FOLDER / GRAPH_FILE)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("per la proposició 19 del tema 1", [("T1.19", "cita")]),
        ("(vegeu Corol·lari 18(ii))", [("T2.18", "cita")]),
        ("les definicions 2 i 3 del tema 6", [("T6.2", "cita"), ("T6.3", "cita")]),
        ("el resultat 79 del resum de teoria", [("T3.25", "cita")]),
        ("pel teorema de Weierstrass", [("T2.23", "cita")]),
        ("la secció 3.2 i l'any 1900", []),
    ],
)
def test_citations(reader: TextReader, text: str, expected: list[tuple[str, str]]) -> None:
    found = [(m.item_id, m.layer) for m in reader.mentions(text, 2, reader.end_of_topic(6))]
    assert [f for f in found if f[1] == "cita"] == expected


def test_the_longest_name_wins(reader: TextReader) -> None:
    def used(text: str) -> list[str]:
        return [m.item_id for m in reader.mentions(text, 6, reader.end_of_topic(6))]

    assert used("una successió de Cauchy") == ["T1.20"]  # not also «successió»
    assert used("és uniformement contínua") == ["T2.25"]  # not also «contínua»


def test_prose_is_not_searched_inside_formulas_nor_formulas_in_prose(reader: TextReader) -> None:
    end = reader.end_of_topic(6)
    assert reader.mentions(r"$\text{compacte}$", 6, end) == []
    assert [m.item_id for m in reader.mentions(r"$\overline{A}$", 6, end)] == ["T1.16"]
    assert reader.mentions(r"\overline{A}", 6, end) == []


def test_the_shipped_graph_is_the_one_the_course_gives(graph: KnowledgeGraph) -> None:
    built = build_graph(authored_course(), load_notions(FOLDER / NOTIONS_FILE), load_proposals(FOLDER / PROPOSALS_FILE))
    assert dump_graph(built) == (FOLDER / GRAPH_FILE).read_text(encoding="utf-8"), (
        "backend/graf/graf.json is stale: uv run python scripts/build_graph.py"
    )
    assert set(built.edges) == set(graph.edges) and len(built.edges) == len(graph.edges)


def test_every_node_exists(graph: KnowledgeGraph) -> None:
    course = authored_course()
    nodes = {n for e in graph.edges for n in (e.source, e.target)}
    steps = {f"{ex.id}/{s.id}" for ex in course.exercises.values() for s in ex.steps}
    misconceptions = {f"concepcio:{m}" for m in course.misconceptions}
    assert nodes <= {*course.theory, *course.exercises, *steps, *misconceptions}


def test_nothing_in_the_notes_rests_on_itself(graph: KnowledgeGraph) -> None:
    assert graph.cycles() == []


def test_an_edge_goes_from_what_needs_to_what_is_needed(graph: KnowledgeGraph) -> None:
    order = {item_id: i for i, item_id in enumerate(authored_course().theory)}
    behind = graph.everything_behind(["T2.23"])  # Weierstrass
    assert {"T1.24", "T1.26", "T2.14", "T2.21"} <= behind and not {"T6.18", "T5.28"} & behind
    items = [e for e in graph.edges if e.source in order]
    backwards = [e for e in items if order[e.target] < order[e.source]]
    assert len(backwards) > 0.95 * len(items)  # the notes explain things before using them


def test_every_result_in_several_variables_rests_on_the_first_topics(graph: KnowledgeGraph) -> None:
    """A path exists from what a student knows first (distance, open sets) to each definition and result later on."""
    results = [it for it in authored_course().theory.values() if it.topic > 1 and it.kind in ("teorema", "proposicio")]
    assert results
    for item in results:
        assert {"T1.5", "T1.11"} & graph.everything_behind([item.id]), item.id


def test_each_edge_says_why_in_one_line(graph: KnowledgeGraph) -> None:
    for e in graph.edges:
        assert e.evidence and "\n" not in e.reason
    (edge,) = [e for e in graph.needs("T1.26") if e.target == "T1.28"]
    assert edge.reason == "la demostració cita «Lema 28»"


def test_the_results_a_proof_cites_before_the_notes_reach_them(graph: KnowledgeGraph) -> None:
    """Each one is explained in docs/graf.md. A new one is a wrong citation or a proof that has moved."""
    order = {item_id: i for i, item_id in enumerate(authored_course().theory)}
    cited = graph.only(layers=["cita"], parts=["demostracio"])
    assert {(e.source, e.target) for e in cited.edges if order[e.target] > order[e.source]} == {
        ("T1.26", "T1.28"),
        ("T1.26", "T1.29"),
        ("T1.26", "T1.30"),
        ("T2.18", "T2.20"),
        ("T2.28", "T3.25"),
        ("T4.13", "T4.14"),
    }
