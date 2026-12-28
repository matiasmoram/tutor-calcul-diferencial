"""What each step or exercise practises, in notions coarse enough to gather evidence about a student (docs/graf.md)."""

from collections.abc import Sequence

from core.course.domain.entities.course import Course
from core.course.domain.entities.knowledge_graph import KnowledgeGraph
from core.course.domain.entities.practice_notion import PracticeNotion


class PracticeMap:
    """The sections of the notes, with the crowded ones split into the authored `groups`."""

    def __init__(self, course: Course, graph: KnowledgeGraph, groups: Sequence[PracticeNotion]) -> None:
        self._course = course
        self._by_sheet = graph.only(layers=["fitxa"], parts=["pas"])
        self._by_text = graph.only(layers=["cita", "usa"], parts=["objectiu"])
        apart = {item for g in groups for item in g.items}
        sections = [
            PracticeNotion(
                id=s.id,
                name=s.title,
                items=[it.id for it in course.theory.values() if it.section == s.id and it.id not in apart],
            )
            for topic in course.topics
            for s in topic.sections
        ]
        self.notions = {n.id: n for n in [*sections, *groups]}
        self._of_item: dict[str, str] = {item: n.id for n in self.notions.values() for item in n.items}

    def notions_of(self, node: str) -> set[str]:
        """Of an item, its notion. Of a step (`t2-1a/domini`), those of the theory its sheet gives it or, if it gives
        none, those its title and objective name: empty for a step of mere algebra. Of an exercise, those of its steps."""
        if node in self._of_item:
            return self._grouped([node])
        if node in self._course.exercises:
            return {n for s in self._course.exercise(node).steps for n in self.notions_of(f"{node}/{s.id}")}
        cited = self._by_sheet.needs(node) or self._by_text.needs(node)
        return self._grouped([e.target for e in cited])

    def _grouped(self, items: Sequence[str]) -> set[str]:
        return {self._of_item[i] for i in items if i in self._of_item}
