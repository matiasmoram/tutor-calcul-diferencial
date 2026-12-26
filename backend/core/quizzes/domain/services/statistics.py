"""Which statements a group gets wrong, counted over its sessions."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from statistics import fmean

from pydantic import BaseModel

from core.quizzes.domain.values.quiz_id import QuizId
from core.quizzes.domain.values.quiz_practice import GradedQuiz, QuizPractice
from core.shared.domain.attendance import Visit, students_in

MISSED_STATEMENTS = 10  # the most missed, the ones worth a look in class


class QuizSourceStatistics(BaseModel):
    source_id: str
    sessions: int
    students: int
    grade: float  # 0..100, on average
    correct: int
    justified: int
    total: int


class MissedStatement(BaseModel):
    quiz_id: QuizId
    statement_id: str
    missed: int  # answered wrong, or not answered
    answers: int


class QuizStatistics(BaseModel):
    visits: list[Visit]
    opened: int  # the sessions not handed in included
    grade: float | None  # None: nothing handed in
    correct: int
    justified: int
    total: int
    sources: list[QuizSourceStatistics]  # the most practised first
    missed: list[MissedStatement]  # the most missed first


def quiz_statistics(practices: Sequence[QuizPractice]) -> QuizStatistics:
    handed_in = [(p, p.graded) for p in practices if p.graded]
    by_source: defaultdict[str, list[tuple[QuizPractice, GradedQuiz]]] = defaultdict(list)
    for p, graded in handed_in:
        by_source[p.source_id].append((p, graded))
    answers = [a for _, graded in handed_in for a in graded.answers]
    return QuizStatistics(
        visits=[_visit(p) for p, _ in handed_in],
        opened=len(practices),
        grade=fmean(graded.grade for _, graded in handed_in) if handed_in else None,
        correct=sum(a.correct for a in answers),
        justified=sum(a.justified for a in answers),
        total=len(answers),
        sources=sorted(
            (_source(source_id, sessions) for source_id, sessions in by_source.items()),
            key=lambda s: (-s.sessions, s.source_id),
        ),
        missed=_missed(handed_in),
    )


def _visit(practice: QuizPractice) -> Visit:
    return Visit(at=practice.opened_at, participant_id=practice.participant_id)


def _source(source_id: str, sessions: list[tuple[QuizPractice, GradedQuiz]]) -> QuizSourceStatistics:
    answers = [a for _, graded in sessions for a in graded.answers]
    return QuizSourceStatistics(
        source_id=source_id,
        sessions=len(sessions),
        students=students_in([_visit(p) for p, _ in sessions]),
        grade=fmean(graded.grade for _, graded in sessions),
        correct=sum(a.correct for a in answers),
        justified=sum(a.justified for a in answers),
        total=len(answers),
    )


def _missed(handed_in: list[tuple[QuizPractice, GradedQuiz]]) -> list[MissedStatement]:
    answers: Counter[tuple[QuizId, str]] = Counter()
    missed: Counter[tuple[QuizId, str]] = Counter()
    for p, graded in handed_in:
        for a in graded.answers:
            answers[p.quiz_id, a.statement_id] += 1
            missed[p.quiz_id, a.statement_id] += not a.correct
    worst = sorted((s for s in missed if missed[s]), key=lambda s: (-missed[s], answers[s], s))
    return [
        MissedStatement(quiz_id=s[0], statement_id=s[1], missed=missed[s], answers=answers[s])
        for s in worst[:MISSED_STATEMENTS]
    ]
