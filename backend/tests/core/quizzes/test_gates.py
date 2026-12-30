"""The gates shared by the live quiz generation and the statements written outside the app (domain/services/gates)."""

from collections.abc import Sequence

from core.quizzes.domain.services.gates import REPEATED, accept_verified, gate_drafts
from core.quizzes.domain.values.drafts import StatementDraft
from core.quizzes.domain.values.verification import AuditReview, SolverAnswer
from core.shared.llm.client import JsonObject
from core.shared.math.sympy_checks import CheckResult, MathCheck, evaluate_one
from tests.core.quizzes.builders import ITERATED, check, item, ok_audit, ok_solver, source

REFS = set(source().allowed_refs)
FALSE_CHECK = check("limit", "x*(m*x)/(x**2+(m*x)**2)", "0")


def draft(raw: JsonObject) -> StatementDraft:
    return StatementDraft.model_validate(raw)


class Evaluator:
    """sympy in this process, keeping each batch it was asked."""

    def __init__(self) -> None:
        self.batches: list[list[MathCheck]] = []

    def __call__(self, checks: Sequence[MathCheck]) -> list[CheckResult]:
        self.batches.append(list(checks))
        return [evaluate_one(c) for c in checks]


def test_a_draft_passes_only_the_code_validation_no_repeat_and_its_sympy_checks() -> None:
    drafts = [
        draft(item("A $a$.", checks=[ITERATED])),
        draft(item("Sense teoria.", teoria=["T9.99"])),
        draft(item("Ja hi és.")),
        draft(item("a  $A$!")),  # the first one again, but for case, spacing and punctuation
        draft(item("Falla a sympy.", checks=[FALSE_CHECK])),
        draft(item("B.")),
    ]
    evaluate = Evaluator()
    gated = gate_drafts(drafts, REFS, [draft(item("Ja hi és!"))], evaluate)
    assert [d.statement for d in gated.passed] == ["A $a$.", "B."]
    assert [c.status for c in gated.passed[0].checks] == ["ok"]
    reasons = {d.statement: problems for d, problems in gated.rejected}
    assert list(reasons) == ["Sense teoria.", "Ja hi és.", "a  $A$!", "Falla a sympy."]  # code first, then sympy
    assert any("inexistents" in p for p in reasons["Sense teoria."])
    assert reasons["Ja hi és."] == [REPEATED] and reasons["a  $A$!"] == [REPEATED]
    assert any("FALSA segons sympy" in p for p in reasons["Falla a sympy."])
    assert evaluate.batches == [[*drafts[0].checks, *drafts[4].checks]]  # one batch, of the drafts that passed


def test_sympy_is_not_asked_when_no_draft_passes_the_code_validation() -> None:
    evaluate = Evaluator()
    gated = gate_drafts([draft(item("A.", teoria=["T9.99"]))], REFS, [], evaluate)
    assert gated.passed == [] and len(gated.rejected) == 1
    assert evaluate.batches == []


def test_an_accepted_statement_carries_what_the_solver_said_and_its_round() -> None:
    drafts = [draft(item("A.")), draft(item("B.", "cert")), draft(item("C."))]
    answers = [SolverAnswer.model_validate(a) for a in ok_solver(["fals", "fals"])["respostes"]]  # C. unanswered
    answers[0] = answers[0].model_copy(update={"justification": "contraexemple", "confidence": "mitjana"})
    reviews = [AuditReview.model_validate(r) for r in ok_audit(3)["revisions"]]
    verdict = accept_verified(drafts, answers, reviews, 4)
    (accepted,) = verdict.passed
    assert accepted.statement == "A." and accepted.verification is not None
    assert (accepted.verification.solver_justification, accepted.verification.confidence) == (
        "contraexemple",
        "mitjana",
    )
    assert accepted.verification.round == 4
    reasons = {d.statement: problems for d, problems in verdict.rejected}
    assert list(reasons) == ["B.", "C."]
    assert "diu que és fals, no cert" in reasons["B."][0]
    assert reasons["C."] == ["el solucionador independent no l'ha resolta"]
