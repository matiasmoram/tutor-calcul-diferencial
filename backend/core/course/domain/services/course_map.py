"""What surrounds a result of the notes or an exercise in the graph, as a student may see it.

The theory of the steps of an exercise is left out: naming a theorem names the strategy (docs/tutor.md)."""

from collections.abc import Collection

from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.values.edge import Edge, Layer

_SUREST_FIRST: tuple[Layer, ...] = ("cita", "usa", "proposada")


class Neighbour(BaseModel):
    """A node beside the one looked at, and why. No reasons: it is further away, behind another one."""

    id: str
    reasons: list[Edge]


class Neighbourhood(BaseModel):
    needs: list[Neighbour]  # items, in the order of the notes
    needed_by: list[Neighbour]  # the same
    exercises: list[Neighbour]  # whose statement uses the item


class CourseMap:
    def __init__(self, course: Course, graph: KnowledgeGraph) -> None:
        self._course = course
        notes = [e for e in graph.edges if e.source in course.theory]
        statements = [e for e in graph.edges if e.source in course.exercises and e.part in ("enunciat", "fons")]
        self._notes = KnowledgeGraph(edges=notes)
        self._meaning = self._notes.only(parts=["enunciat"])
        self._exercises = KnowledgeGraph(edges=statements)

    def links(self) -> dict[Layer, dict[str, list[str]]]:
        """What each item of the notes needs, for the drawing of the whole course: every pair once, in its surest layer."""
        out: dict[Layer, dict[str, list[str]]] = {}
        seen: set[tuple[str, str]] = set()
        for layer in _SUREST_FIRST:
            items = out.setdefault(layer, {})
            for e in self._notes.only(layers=[layer]).edges:
                if (e.source, e.target) not in seen:
                    seen.add((e.source, e.target))
                    items.setdefault(e.source, []).append(e.target)
        return out

    def around(self, node: str) -> Neighbourhood:
        """Of an item or of an exercise; raises if the course has neither."""
        if node[:1] == "t":
            return self._around_exercise(node)
        item = self._course.theory_item(node).id
        return Neighbourhood(
            needs=self._items(self._notes.needs(item), self._notes.everything_behind([item]), "target"),
            needed_by=self._items(self._notes.needed_by(item), self._notes.everything_after([item]), "source"),
            exercises=_grouped(self._told(item), "source", self._course.exercises),
        )

    def _around_exercise(self, exercise_id: str) -> Neighbourhood:
        """What to know before it: what its statement and its background name and, behind that, only definitions, which are
        what a statement needs to be understood. Neither the item it proves nor the theory of its steps, unless named."""
        exercise = self._course.exercise(exercise_id)
        reserved = self._course.reserved_ids(exercise)
        steps = {ref.item_id for step in exercise.steps for ref in step.theory}
        direct = [e for e in self._exercises.needs(exercise.id) if e.target not in reserved]
        behind = {
            i
            for i in self._meaning.everything_behind({e.target for e in direct}) - reserved - steps
            if self._course.theory[i].kind == "definicio"
        }
        return Neighbourhood(needs=self._items(direct, behind, "target"), needed_by=[], exercises=[])

    def exercises_naming(self, item: str) -> list[str]:
        """In the order of the collection."""
        return [n.id for n in _grouped(self._told(item), "source", self._course.exercises)]

    def _told(self, item: str) -> list[Edge]:
        """The exercises that name the item, but not those it solves."""
        solved = {ex.id for ex in self._course.exercises.values() if item in self._course.reserved_ids(ex)}
        return [e for e in self._exercises.needed_by(item) if e.source not in solved]

    def _items(self, direct: list[Edge], all_of_them: Collection[str], end: str) -> list[Neighbour]:
        near = {n.id: n for n in _grouped(direct, end, self._course.theory)}
        return [near.get(i, Neighbour(id=i, reasons=[])) for i in self._course.theory if i in near or i in all_of_them]


def _grouped(edges: list[Edge], end: str, order: Collection[str]) -> list[Neighbour]:
    """The nodes at that end of the edges, in the given order, each with its reasons."""
    reasons: dict[str, list[Edge]] = {}
    for e in edges:
        reasons.setdefault(e.source if end == "source" else e.target, []).append(e)
    return [Neighbour(id=i, reasons=reasons[i]) for i in order if i in reasons]
