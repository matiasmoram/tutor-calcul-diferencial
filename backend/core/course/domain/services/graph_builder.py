"""The knowledge graph of the course, read from its text: the same content gives the same graph, edge by edge."""

import re
from collections.abc import Iterable, Iterator, Sequence
from typing import NamedTuple

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.entities.notion import Notion
from core.course.domain.services.citations import CitationKey, citation_keys
from core.course.domain.values.edge import Edge, Layer, Part
from core.shared.domain.ids import TheoryItemId

MATH = re.compile(r"\$\$.*?\$\$|\$[^$]*\$", re.DOTALL)
_KINDS = {
    "definici": "Definició",
    "teorem": "Teorema",
    "proposici": "Proposició",
    "lem": "Lema",
    "corol": "Corol·lari",
    "observaci": "Observació",
    "exempl": "Exemple",
}
# The notes and the sheets write "la proposició 19 del tema 1", "Corol·lari 18(ii)", "les definicions 2 i 3" and
# "resultat 76 del resum de teoria": looser than what the tutor may write (`citations.CITATION`).
_PART = r"(?:\s*\([a-z]{1,3}\))*"
_NUMBERED = re.compile(
    rf"\b(definici|teorem|proposici|lem|corol|observaci|exempl)\w*(?:·lari\w*)?\s+(\d+)(?![.\d]){_PART}"
    rf"(?:\s*(?:i|,)\s+(\d+)(?![.\d]){_PART})?(?:,?\s*(?:\((?:del\s+)?tema\s+(\d)\)|del\s+tema\s+(\d)))?",
    re.IGNORECASE,
)
_SUMMARY = re.compile(r"\bresultat\s+(\d+)\s+del\s+resum", re.IGNORECASE)


class Mention(NamedTuple):
    item_id: TheoryItemId
    layer: Layer
    words: str  # as the text has them; for a formula, whose pieces say little, the name of the notion
    in_formula: bool = False


class _Match(NamedTuple):
    start: int
    end: int
    items: list[TheoryItemId]
    layer: Layer
    formula_of: str = ""  # the notion, when it was found inside a formula


class TextReader:
    """Finds in a text the items it cites and the notions it uses."""

    def __init__(self, course: Course, notions: Sequence[Notion]) -> None:
        self._order = {item_id: i for i, item_id in enumerate(course.theory)}
        self._last_of_topic = {it.topic: self._order[it.id] for it in course.theory.values()}
        self._keys: dict[CitationKey, TheoryItemId] = citation_keys(course.theory.values())
        self._summary = {str(it.summary_ref): it.id for it in course.theory.values()}
        self._notions = [
            (
                n,
                [re.compile(rf"(?<!\w)(?:{p})(?!\w)", re.IGNORECASE) for p in n.words],
                [re.compile(p) for p in n.formulas],
            )
            for n in notions
        ]

    def order(self, item_id: str) -> int:
        """Place of an item in the notes."""
        return self._order[item_id]

    def end_of_topic(self, topic: int | None) -> int:
        """Where an exercise stands: its student has seen the whole topic."""
        return self._last_of_topic.get(topic or 0, len(self._order))

    def mentions(self, text: str, topic: int | None, place: int) -> list[Mention]:
        """What `text`, which stands at `place` in the notes, cites and uses. Of two names that overlap the longer one
        counts: «norma matricial» is no «norma»."""
        prose = MATH.sub(lambda m: "\0" * len(m[0]), text)
        formulas = "".join(c if p == "\0" else "\0" for c, p in zip(text, prose, strict=True))
        found = [*self._numbered(prose, topic), *self._named(prose, formulas, place)]
        taken: list[_Match] = []
        for m in sorted(found, key=lambda m: (m.start - m.end, m.start)):
            if all(m.end <= t.start or t.end <= m.start for t in taken):
                taken.append(m)
        return [
            Mention(item, m.layer, m.formula_of or " ".join(text[m.start : m.end].split()), bool(m.formula_of))
            for m in sorted(taken)
            for item in m.items
        ]

    def _numbered(self, prose: str, topic: int | None) -> Iterator[_Match]:
        for m in _NUMBERED.finditer(prose):
            kind = _KINDS[m[1].lower()]
            of_topic = int(m[4] or m[5] or topic or 0)
            items = [self._keys.get((kind, of_topic, int(n))) for n in (m[2], m[3]) if n]
            yield _Match(m.start(), m.end(), [i for i in items if i], "cita")
        for m in _SUMMARY.finditer(prose):
            item = self._summary.get(m[1])
            yield _Match(m.start(), m.end(), [item] if item else [], "cita")

    def _named(self, prose: str, formulas: str, place: int) -> Iterator[_Match]:
        for notion, words, maths in self._notions:
            if notion.since and place < self._order[notion.since]:
                continue
            if notion.until and place > self._order[notion.until]:
                continue
            items = [notion.item_id] if notion.item_id else []
            layer: Layer = "cita" if notion.kind == "result" else "usa"
            for pattern in words:
                yield from (_Match(m.start(), m.end(), items, layer) for m in pattern.finditer(prose))
            for pattern in maths:
                found = pattern.finditer(formulas)
                yield from (_Match(m.start(), m.end(), items, layer, f"{notion.name}, en fórmules") for m in found)


def build_graph(course: Course, notions: Sequence[Notion], proposed: Iterable[Edge] = ()) -> KnowledgeGraph:
    reader = TextReader(course, notions)
    edges: list[Edge] = []
    for it in course.theory.values():
        place = reader.order(it.id)
        edges += _read(reader, it.id, "enunciat", it.statement, it.topic, place)
        edges += _read(reader, it.id, "demostracio", it.proof, it.topic, place)
    for ex in course.exercises.values():
        edges += _exercise_edges(reader, ex)
    return KnowledgeGraph(edges=[*edges, *proposed])


def _read(reader: TextReader, source: str, part: Part, text: str, topic: int | None, place: int) -> list[Edge]:
    """One edge per item, layer and part, with the first words that show it, those of a formula only if
    there are no others; an item does not need itself."""
    seen: dict[tuple[Layer, TheoryItemId], Edge] = {}
    for m in sorted(reader.mentions(text, topic, place), key=lambda m: m.in_formula):
        if m.item_id != source:
            edge = Edge(source=source, target=m.item_id, layer=m.layer, part=part, evidence=m.words)
            seen.setdefault((m.layer, m.item_id), edge)
    return list(seen.values())


def _exercise_edges(reader: TextReader, ex: Exercise) -> list[Edge]:
    place = reader.end_of_topic(ex.topic)
    edges = _read(reader, ex.id, "enunciat", ex.statement_md(), ex.topic, place)
    edges += _authored(ex.id, "fons", ((r.item_id, r) for r in ex.theory))
    edges += _authored(ex.id, "reservada", ((r.item_id, r) for r in ex.reserved_theory))
    for s in ex.steps:
        node = f"{ex.id}/{s.id}"
        edges += _read(reader, node, "objectiu", f"{s.title}\n{s.objective}", ex.topic, place)
        edges += _read(reader, node, "pas", f"{s.idea}\n{s.detail}", ex.topic, place)
        edges += _authored(node, "pas", ((r.item_id, r) for r in s.theory))
    mistakes = [(f"concepcio:{m.misconception}", m.id) for m in ex.common_mistakes if m.misconception]
    return edges + _authored(ex.id, "error", mistakes)


def _authored(source: str, part: Part, cited: Iterable[tuple[str, str]]) -> list[Edge]:
    """One edge per target, with every place of the sheet that names it."""
    found: dict[str, list[str]] = {}
    for target, evidence in cited:
        found.setdefault(target, []).append(evidence)
    return [
        Edge(source=source, target=target, layer="fitxa", part=part, evidence=", ".join(dict.fromkeys(evidence)))
        for target, evidence in found.items()
    ]
