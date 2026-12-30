"""What a written statement goes through before it is verified, and the code decision on its verification. The live
generation (`QuizGenerator`) and the statements written outside the app (scripts/afirmacions_offline.py) share them,
so both kinds of quiz pass the same rules."""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass

from core.quizzes.domain.entities.statement import StatementVerification
from core.quizzes.domain.services.judging import judge
from core.quizzes.domain.services.validation import (
    all_checks,
    check_problems,
    normal_key,
    validate_draft,
    with_results,
)
from core.quizzes.domain.values.drafts import StatementDraft
from core.quizzes.domain.values.verification import AuditReview, SolverAnswer
from core.shared.math.sympy_checks import CheckResult, MathCheck

REPEATED = "repeteix una afirmació que ja hi és"

type Rejected = list[tuple[StatementDraft, list[str]]]


@dataclass(frozen=True)
class Gated:
    """The statements that passed, in the order given, and the rejected ones with their reasons."""

    passed: list[StatementDraft]
    rejected: Rejected


def gate_drafts(
    drafts: Sequence[StatementDraft],
    refs: Collection[str],
    known: Iterable[StatementDraft],
    evaluate: Callable[[Sequence[MathCheck]], Sequence[CheckResult]],
) -> Gated:
    """The code validation, no repeat of a `known` statement nor of an earlier draft, then the sympy checks of those
    that pass, all in one `evaluate` call (none when no draft passes). `evaluate` is CPU-bound: run this in a worker
    thread from async code."""
    seen = {normal_key(d.statement) for d in known}
    candidates: list[StatementDraft] = []
    rejected: Rejected = []
    for d in drafts:
        problems = validate_draft(d, refs)
        key = normal_key(d.statement)
        if key in seen:
            problems.append(REPEATED)
        seen.add(key)
        if problems:
            rejected.append((d, problems))
        else:
            candidates.append(d)
    if not candidates:
        return Gated(passed=[], rejected=rejected)
    checked = [(d, check_problems(d)) for d in with_results(candidates, evaluate(all_checks(candidates)))]
    return Gated(passed=[d for d, p in checked if not p], rejected=[*rejected, *((d, p) for d, p in checked if p)])


def accept_verified(
    drafts: Sequence[StatementDraft], answers: Sequence[SolverAnswer], reviews: Sequence[AuditReview], round_number: int
) -> Gated:
    """`judging.judge` on the blind solver's answers and the audit's reviews of `drafts` (numbered from 1 in that
    order). An accepted statement carries the solver's justification and confidence, and the round that verified it."""
    by_num = {a.num: a for a in answers}
    passed: list[StatementDraft] = []
    rejected: Rejected = []
    for i, (d, problems) in enumerate(zip(drafts, judge(drafts, answers, reviews), strict=True), 1):
        if problems:
            rejected.append((d, problems))
            continue
        s = by_num[i]  # judge accepts no statement the solver left unanswered
        verification = StatementVerification(
            solver_justification=s.justification, confidence=s.confidence, round=round_number
        )
        passed.append(d.model_copy(update={"verification": verification}))
    return Gated(passed=passed, rejected=rejected)
