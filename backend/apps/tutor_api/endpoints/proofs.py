""" "Ordena la demostració": the student rebuilds a proof of the notes from its lines, shuffled and with some that do not
belong. No model is called and nothing is stored: the marking is a rule over what each line uses."""

from fastapi import APIRouter, Depends

from apps.tutor_api.connections import get_connection_finder
from apps.tutor_api.dependencies import get_course, get_proofs, rate_limited
from apps.tutor_api.schemas.proofs import (
    AnswerRequest,
    CheckedAnswerResponse,
    CheckedOrderResponse,
    OrderRequest,
    ProofResponse,
    ProofSummaryResponse,
)
from core.connections.application.connection_finder import ConnectionFinder
from core.course.domain.entities.course import Course
from core.proofs.application.answer_checker import AnswerChecker, AnswerCheckerInput
from core.proofs.application.order_checker import OrderChecker, OrderCheckerInput
from core.proofs.domain.entities.proof import ProofCatalog
from core.proofs.domain.values.ids import proof_id_of

router = APIRouter()


def _get_order_checker(catalog: ProofCatalog = Depends(get_proofs)) -> OrderChecker:
    return OrderChecker(catalog)


def _get_answer_checker(catalog: ProofCatalog = Depends(get_proofs)) -> AnswerChecker:
    return AnswerChecker(catalog)


@router.get("/api/ordena")
async def list_proofs(
    catalog: ProofCatalog = Depends(get_proofs), course: Course = Depends(get_course)
) -> list[ProofSummaryResponse]:
    return [ProofSummaryResponse.from_entity(p, course) for p in catalog.proofs.values()]


@router.get("/api/ordena/{proof_id}")
async def get_proof(
    proof_id: str, catalog: ProofCatalog = Depends(get_proofs), course: Course = Depends(get_course)
) -> ProofResponse:
    return ProofResponse.from_entity(catalog.proof(proof_id_of(proof_id)), course)


@router.post("/api/ordena/{proof_id}/comprova", dependencies=[Depends(rate_limited)])
async def check_order(
    proof_id: str,
    body: OrderRequest,
    checker: OrderChecker = Depends(_get_order_checker),
    finder: ConnectionFinder = Depends(get_connection_finder),
) -> CheckedOrderResponse:
    """Marks the lines sent, finished or not. Sent one at a time, they tell which ones are wrong: a few requests are
    enough, and that is fine, because nothing is graded or kept. The rate limit only bounds the load on the server."""
    checked = await checker.check(OrderCheckerInput(proof_id=proof_id_of(proof_id), order=body.ordre))
    onward = (await finder.now()).after_proof(proof_id) if checked.mark.outcome == "completa" else None
    return CheckedOrderResponse.from_entity(checked, onward)


@router.post("/api/ordena/{proof_id}/preguntes/{number}", dependencies=[Depends(rate_limited)])
async def check_answer(
    proof_id: str, number: int, body: AnswerRequest, checker: AnswerChecker = Depends(_get_answer_checker)
) -> CheckedAnswerResponse:
    checked = await checker.check(
        AnswerCheckerInput(proof_id=proof_id_of(proof_id), question=number, option=body.opcio)
    )
    return CheckedAnswerResponse.from_entity(checked)
