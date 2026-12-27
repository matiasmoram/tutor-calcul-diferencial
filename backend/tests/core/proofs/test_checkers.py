import pytest

from core.proofs.application.answer_checker import AnswerChecker, AnswerCheckerInput
from core.proofs.application.order_checker import CheckedOrder, OrderChecker, OrderCheckerInput
from core.proofs.domain.entities.proof import Proof, ProofCatalog
from core.proofs.domain.exceptions import UnknownProofException, UnknownQuestionException
from core.proofs.domain.values.ids import ProofId
from tests.core.proofs.builders import proof_of, raw_line

PROOF = proof_of(raw_line("a"), raw_line("b", ["a"]))
CATALOG = ProofCatalog(proofs={PROOF.id: PROOF})


async def _check(proof: Proof, ids: list[str]) -> CheckedOrder:
    keys = {line.id: key for key, line in proof.shuffled.items()}
    return await OrderChecker(CATALOG).check(OrderCheckerInput(proof_id=proof.id, order=[keys[i] for i in ids]))


async def test_the_questions_come_only_with_the_whole_proof() -> None:
    assert (await _check(PROOF, ["a"])).questions == []
    assert (await _check(PROOF, ["b", "a"])).questions == []
    complete = await _check(PROOF, ["a", "b"])
    assert complete.mark.outcome == "completa" and complete.questions == PROOF.questions


async def test_an_answer_gets_help_only_when_it_is_wrong() -> None:
    checker = AnswerChecker(CATALOG)
    right = await checker.check(AnswerCheckerInput(proof_id=PROOF.id, question=0, option=0))
    wrong = await checker.check(AnswerCheckerInput(proof_id=PROOF.id, question=0, option=1))
    assert (right.right, right.help) == (True, "")
    assert (wrong.right, wrong.help) == (False, "Torna-hi.")


async def test_an_unknown_proof_or_question() -> None:
    with pytest.raises(UnknownProofException):
        await OrderChecker(CATALOG).check(OrderCheckerInput(proof_id=ProofId("cap"), order=[]))
    with pytest.raises(UnknownQuestionException):
        await AnswerChecker(CATALOG).check(AnswerCheckerInput(proof_id=PROOF.id, question=1, option=0))
