from pydantic import BaseModel

from core.proofs.domain.entities.proof import ProofCatalog, Question
from core.proofs.domain.services.marking import mark
from core.proofs.domain.values.ids import LineKey, ProofId
from core.proofs.domain.values.mark import Mark


class OrderCheckerInput(BaseModel):
    proof_id: ProofId
    order: list[LineKey]


class CheckedOrder(BaseModel):
    mark: Mark
    questions: list[Question]  # only once the proof is complete


class OrderChecker:
    """Marks the order in which a student has put the lines of a proof."""

    def __init__(self, catalog: ProofCatalog) -> None:
        self._catalog = catalog

    async def check(self, data: OrderCheckerInput) -> CheckedOrder:
        proof = self._catalog.proof(data.proof_id)
        result = mark(proof, proof.lines_of(data.order))
        return CheckedOrder(mark=result, questions=proof.questions if result.outcome == "completa" else [])
