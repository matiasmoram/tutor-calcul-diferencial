"""Which mistakes a group finds and which it misses, counted over its sessions."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from statistics import fmean

from pydantic import BaseModel

from core.mistakes.domain.values.mistake_kind import SourceKind
from core.mistakes.domain.values.mistake_practice import MistakePractice
from core.shared.domain.attendance import Visit, students_in


class MistakeSourceStatistics(BaseModel):
    source_kind: SourceKind
    source_id: str
    sessions: int
    students: int
    score: float  # 0..100, on average
    found: int
    total: int


class MistakeKindStatistics(BaseModel):
    kind: str
    found: int
    total: int


class MistakeStatistics(BaseModel):
    visits: list[Visit]
    opened: int  # the sessions with nothing handed in included
    score: float | None  # None: nothing handed in
    found: int
    total: int
    false_positives: int
    sources: list[MistakeSourceStatistics]  # the most practised first
    kinds: list[MistakeKindStatistics]  # the most missed first


def mistake_statistics(practices: Sequence[MistakePractice]) -> MistakeStatistics:
    """Only sessions with something handed in count, by what was handed in: a document per parts may be half done."""
    handed_in = [p for p in practices if p.submissions]
    by_source: defaultdict[tuple[SourceKind, str], list[MistakePractice]] = defaultdict(list)
    for p in handed_in:
        by_source[p.source_kind, p.source_id].append(p)
    sources = [_source(kind, source_id, sessions) for (kind, source_id), sessions in by_source.items()]
    found, total = _found(handed_in)
    return MistakeStatistics(
        visits=[_visit(p) for p in handed_in],
        opened=len(practices),
        score=_score(handed_in) if handed_in else None,
        found=found,
        total=total,
        false_positives=sum(s.false_positives for p in handed_in for s in p.submissions),
        sources=sorted(sources, key=lambda s: (-s.sessions, s.source_id)),
        kinds=_kinds(handed_in),
    )


def _visit(practice: MistakePractice) -> Visit:
    return Visit(at=practice.opened_at, participant_id=practice.participant_id)


def _score(sessions: list[MistakePractice]) -> float:
    """Every session weighs the same, however many parts it has."""
    return fmean(fmean(s.score for s in p.submissions) for p in sessions)


def _found(sessions: list[MistakePractice]) -> tuple[int, int]:
    mistakes = [m for p in sessions for s in p.submissions for m in s.mistakes]
    return sum(m.found for m in mistakes), len(mistakes)


def _source(kind: SourceKind, source_id: str, sessions: list[MistakePractice]) -> MistakeSourceStatistics:
    found, total = _found(sessions)
    return MistakeSourceStatistics(
        source_kind=kind,
        source_id=source_id,
        sessions=len(sessions),
        students=students_in([_visit(p) for p in sessions]),
        score=_score(sessions),
        found=found,
        total=total,
    )


def _kinds(sessions: list[MistakePractice]) -> list[MistakeKindStatistics]:
    total: Counter[str] = Counter()
    found: Counter[str] = Counter()
    for mistake in (m for p in sessions for s in p.submissions for m in s.mistakes):
        total[mistake.kind] += 1
        found[mistake.kind] += mistake.found
    return [
        MistakeKindStatistics(kind=k, found=found[k], total=total[k])
        for k in sorted(total, key=lambda k: (found[k] - total[k], k))
    ]
