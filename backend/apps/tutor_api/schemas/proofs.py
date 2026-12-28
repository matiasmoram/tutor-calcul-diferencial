"""The JSON of "Ordena la demostració". What a student gets never says which lines do not belong nor what each line uses."""

from collections.abc import Iterable

from pydantic import BaseModel, Field

from apps.tutor_api.schemas.connections import NextStepResponse
from apps.tutor_api.schemas.course import TheoryIndexEntryResponse
from core.connections.domain.values.next_step import NextStep
from core.course.domain.entities.course import Course
from core.proofs.application.answer_checker import CheckedAnswer
from core.proofs.application.order_checker import CheckedOrder
from core.proofs.domain.entities.proof import Proof, Question
from core.proofs.domain.values.ids import LineKey
from core.proofs.domain.values.mark import Outcome

MAX_LINES = 50


class OrderRequest(BaseModel):
    ordre: list[LineKey] = Field(min_length=1, max_length=MAX_LINES)


class AnswerRequest(BaseModel):
    opcio: int = Field(ge=0)


class ProofSummaryResponse(BaseModel):
    id: str
    titol: str
    linies_bones: int  # how many lines the proof has, without the ones that do not belong
    apunts: TheoryIndexEntryResponse  # the item of the notes, without its text: it contains the proof

    @classmethod
    def from_entity(cls, proof: Proof, course: Course) -> "ProofSummaryResponse":
        return cls(
            id=proof.id,
            titol=proof.title,
            linies_bones=len(proof.lines),
            apunts=TheoryIndexEntryResponse.from_entity(course.theory_item(proof.theory)),
        )


class LineResponse(BaseModel):
    id: str
    text: str


class ProofResponse(ProofSummaryResponse):
    enunciat: str
    avis: str
    linies: list[LineResponse]  # shuffled, with the ones that do not belong among them

    @classmethod
    def from_entity(cls, proof: Proof, course: Course) -> "ProofResponse":
        return cls(
            **ProofSummaryResponse.from_entity(proof, course).model_dump(),
            enunciat=proof.statement.strip(),
            avis=proof.notice.strip(),
            linies=[LineResponse(id=key, text=line.text) for key, line in proof.shuffled.items()],
        )


class QuestionResponse(BaseModel):
    text: str
    opcions: list[str]

    @classmethod
    def from_entity(cls, question: Question) -> "QuestionResponse":
        return cls(text=question.text, opcions=question.options)


class CheckedOrderResponse(BaseModel):
    resultat: Outcome
    posicio: int | None  # of the first line that fails, from 0: the ones before it are right
    avis: str
    preguntes: list[QuestionResponse]  # only when the proof is complete
    passos: list[NextStepResponse]  # the same

    @classmethod
    def from_entity(cls, checked: CheckedOrder, steps: Iterable[NextStep]) -> "CheckedOrderResponse":
        return cls(
            resultat=checked.mark.outcome,
            posicio=checked.mark.position,
            avis=checked.mark.feedback,
            preguntes=[QuestionResponse.from_entity(q) for q in checked.questions],
            passos=[NextStepResponse.from_entity(s) for s in steps],
        )


class CheckedAnswerResponse(BaseModel):
    correcta: bool
    ajuda: str

    @classmethod
    def from_entity(cls, checked: CheckedAnswer) -> "CheckedAnswerResponse":
        return cls(correcta=checked.right, ajuda=checked.help)
