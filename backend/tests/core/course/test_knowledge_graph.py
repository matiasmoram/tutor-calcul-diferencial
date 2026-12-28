from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.values.edge import Edge, Layer


def _graph(*pairs: tuple[str, str], layer: Layer = "cita") -> KnowledgeGraph:
    return KnowledgeGraph(
        edges=[Edge(source=a, target=b, layer=layer, part="demostracio", evidence="") for a, b in pairs]
    )


def test_what_is_behind_and_after_a_node_follows_the_chain() -> None:
    graph = _graph(("C", "B"), ("B", "A"), ("D", "A"))
    assert graph.everything_behind(["C"]) == {"A", "B"}
    assert graph.everything_after(["A"]) == {"B", "C", "D"}
    assert graph.everything_behind(["nothing"]) == set()


def test_a_cycle_is_reported_once_and_counts_as_needing_itself() -> None:
    graph = _graph(("A", "B"), ("B", "A"), ("C", "A"))
    assert graph.cycles() == [["A", "B"]]
    assert graph.everything_behind(["A"]) == {"A", "B"}


def test_a_layer_can_be_left_out() -> None:
    graph = KnowledgeGraph(edges=[*_graph(("B", "A")).edges, *_graph(("C", "A"), layer="proposada").edges])
    assert graph.only(layers=["cita"]).everything_after(["A"]) == {"B"}
    assert graph.only(parts=["enunciat"]).edges == []
