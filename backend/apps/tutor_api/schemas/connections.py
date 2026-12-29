"""The connections between the parts of the web. Field names are the JSON keys the frontend reads (Catalan)."""

from pydantic import BaseModel

from core.connections.domain.entities.broken_results import BrokenResult
from core.connections.domain.entities.material import Onward, Piece, Practice
from core.connections.domain.values.next_step import Activity, NextStep, Reason


class PieceResponse(BaseModel):
    id: str
    titol: str

    @classmethod
    def from_entity(cls, p: Piece) -> "PieceResponse":
        return cls(id=p.id, titol=p.title)


class PracticeResponse(BaseModel):
    """What there is to practise a result of the notes with."""

    document: bool
    questionari: bool
    demostracions: list[PieceResponse]
    reptes: list[PieceResponse]
    exercicis: list[str]

    @classmethod
    def from_entity(cls, p: Practice) -> "PracticeResponse":
        return cls(
            document=p.document,
            questionari=p.quiz,
            demostracions=[PieceResponse.from_entity(x) for x in p.proofs],
            reptes=[PieceResponse.from_entity(x) for x in p.challenges],
            exercicis=p.exercises,
        )


class NextStepResponse(BaseModel):
    """A way on after finishing something. It comes with the reply that finishes it, never before."""

    activitat: Activity
    id: str
    motiu: Reason
    resultat: str | None
    titol: str

    @classmethod
    def from_entity(cls, s: NextStep) -> "NextStepResponse":
        return cls(activitat=s.activity, id=s.id, motiu=s.reason, resultat=s.item, titol=s.title)


class OnwardResponse(BaseModel):
    """Where to go next: the page leaves out what the student has done and shows the first ones. `resolts`: the challenges
    whose solution has just been on screen, for the page to leave them out from now on."""

    passos: list[NextStepResponse]
    resolts: list[str]

    @classmethod
    def from_entity(cls, onward: Onward) -> "OnwardResponse":
        return cls(passos=[NextStepResponse.from_entity(s) for s in onward.steps], resolts=onward.solved)


class BrokenResultResponse(BaseModel):
    """A result that a mistake of the student broke, and the question that shows it."""

    id: str
    pregunta: str

    @classmethod
    def from_entity(cls, b: BrokenResult) -> "BrokenResultResponse":
        return cls(id=b.item, pregunta=b.question)
