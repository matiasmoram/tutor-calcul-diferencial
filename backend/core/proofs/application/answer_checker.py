from pydantic import BaseModel

from core.proofs.domain.entities.proof import ProofCatalog
from core.proofs.domain.values.ids import ProofId


class AnswerCheckerInput(BaseModel):
    proof_id: ProofId
    question: int  # position in the proof's questions, from 0
    option: int


class CheckedAnswer(BaseModel):
    right: bool
    help: str  # empty if it is right


class AnswerChecker:
    """Marks the answer to one of the questions about why a proof works."""

    def __init__(self, catalog: ProofCatalog) -> None:
        self._catalog = catalog

    async def check(self, data: AnswerCheckerInput) -> CheckedAnswer:
        question = self._catalog.proof(data.proof_id).question(data.question)
        right = data.option == question.right
        return CheckedAnswer(right=right, help="" if right else question.help)
