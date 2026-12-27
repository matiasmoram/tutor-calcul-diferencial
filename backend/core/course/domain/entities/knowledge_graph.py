from collections import defaultdict
from collections.abc import Callable, Collection, Iterable
from functools import cached_property

from pydantic import BaseModel

from core.course.domain.values.edge import Edge, Layer, Part


class KnowledgeGraph(BaseModel):
    """What each piece of the course needs, one edge per reason: `source` needs `target`.

    Nodes are ids: items of the notes (`T1.26`), exercises (`t2-1a`), their steps (`t2-1a/domini`) and misconceptions
    (`concepcio:compacitat`)."""

    edges: list[Edge]

    @cached_property
    def _by_source(self) -> dict[str, list[Edge]]:
        out: dict[str, list[Edge]] = defaultdict(list)
        for e in self.edges:
            out[e.source].append(e)
        return dict(out)

    @cached_property
    def _by_target(self) -> dict[str, list[Edge]]:
        out: dict[str, list[Edge]] = defaultdict(list)
        for e in self.edges:
            out[e.target].append(e)
        return dict(out)

    def needs(self, node: str) -> list[Edge]:
        return self._by_source.get(node, [])

    def needed_by(self, node: str) -> list[Edge]:
        return self._by_target.get(node, [])

    def only(self, layers: Collection[Layer] = (), parts: Collection[Part] = ()) -> "KnowledgeGraph":
        """The graph with the edges of those layers and parts; none given, all of them."""
        return KnowledgeGraph(
            edges=[e for e in self.edges if (not layers or e.layer in layers) and (not parts or e.part in parts)]
        )

    def everything_behind(self, nodes: Iterable[str]) -> set[str]:
        """All that `nodes` need, directly or not. A node of `nodes` is in it only if it needs itself."""
        return _reach(nodes, lambda n: [e.target for e in self.needs(n)])

    def everything_after(self, nodes: Iterable[str]) -> set[str]:
        """All that needs `nodes`, directly or not."""
        return _reach(nodes, lambda n: [e.source for e in self.needed_by(n)])

    def cycles(self) -> list[list[str]]:
        """The groups of nodes that need each other, each one a circular argument or a pair of twin definitions."""
        groups: list[list[str]] = []
        seen: set[str] = set()
        for node in self._by_source:
            if node in seen:
                continue
            group = self.everything_behind([node]) & self.everything_after([node])
            if node in group:
                groups.append(sorted(group))
                seen |= group
        return groups


def _reach(start: Iterable[str], step: Callable[[str], Iterable[str]]) -> set[str]:
    out: set[str] = set()
    todo = [n for s in start for n in step(s)]
    while todo:
        node = todo.pop()
        if node not in out:
            out.add(node)
            todo += step(node)
    return out
