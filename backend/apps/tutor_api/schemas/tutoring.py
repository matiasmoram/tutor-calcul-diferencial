from pydantic import BaseModel, Field

from apps.tutor_api.schemas.connections import BrokenResultResponse, NextStepResponse
from apps.tutor_api.schemas.course import ExerciseResponse, SheetSummaryResponse, TheoryItemResponse
from apps.tutor_api.schemas.student_text import StudentText
from core.connections.application.exercise_closer import Closing
from core.course.domain.entities.exercise import Exercise
from core.tutoring.application.opened_session import OpenedSession
from core.tutoring.application.photo_transcriber import TranscriptionResult
from core.tutoring.application.session_resumer import ResumedSession, ResumedTurn
from core.tutoring.application.turn_handler import TurnResult
from core.tutoring.domain.entities.tutor_turn import TutorTurn
from core.tutoring.domain.values.chat_message import TurnOrigin
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.transcription import Transcription
from core.tutoring.domain.values.turn_trace import ModelCall, TurnTrace


class NewSessionRequest(BaseModel):
    exercici_id: StudentText = Field(max_length=20)


class MessageRequest(BaseModel):
    text: StudentText = Field(min_length=1, max_length=4000)
    origen: TurnOrigin = "text"


class PhotoRequest(BaseModel):
    # Under the body limit of the photo route (server.py). Base64 has no control characters to check.
    imatge: str = Field(min_length=1, max_length=9_000_000, description="data:image/...;base64,...")


class StepLabelResponse(BaseModel):
    id: str
    titol: str


class ProgressResponse(BaseModel):
    """How far the student is. Only the steps already done are named: a pending title can give the strategy away. For the
    same reason the items of the notes that the solution uses, what the student's mistakes broke and where to go next are
    empty until the exercise is closed."""

    fets: list[str]
    total: int
    tancat: bool
    teoria: list[str]
    repassa: list[BrokenResultResponse]
    passos: list[NextStepResponse]

    @classmethod
    def of(cls, ex: Exercise, state: SessionState, closing: Closing | None = None) -> "ProgressResponse":
        """`closing`: of a closed session."""
        done = [s.title for s in ex.steps if s.id in state.completed]
        used = dict.fromkeys(r.item_id for s in ex.steps for r in s.theory) if state.closed else ()
        return cls(
            fets=done,
            total=len(ex.steps),
            tancat=state.closed,
            teoria=list(used),
            repassa=[BrokenResultResponse.from_entity(b) for b in closing.broken] if closing else [],
            passos=[NextStepResponse.from_entity(s) for s in closing.steps] if closing else [],
        )


class SheetTheoryResponse(BaseModel):
    id: str
    etiqueta: str
    nom: str
    on: list[str]
    reservada: bool


class SessionResponse(BaseModel):
    session_id: str
    exercici: ExerciseResponse
    llista: SheetSummaryResponse
    # Background theory the student may read from the start (never the items that solve the exercise).
    teoria: list[TheoryItemResponse]
    progres: ProgressResponse
    # Professors only: the solution sheet's outline and the theory it cites.
    passos: list[StepLabelResponse] | None = None
    nota_professor: str | None = None
    resultat: str | None = None
    teoria_fitxa: list[SheetTheoryResponse] | None = None

    @classmethod
    def from_entity(cls, opened: OpenedSession, professor: bool, closing: Closing | None = None) -> "SessionResponse":
        out = cls(
            session_id=opened.session.id,
            exercici=ExerciseResponse.from_entity(opened.exercise),
            llista=SheetSummaryResponse.from_entity(opened.sheet),
            teoria=[TheoryItemResponse.from_entity(it) for it in opened.background_theory],
            progres=ProgressResponse.of(opened.exercise, opened.session.state, closing),
        )
        if professor:
            ex = opened.exercise
            out.passos = [StepLabelResponse(id=s.id, titol=s.title) for s in ex.steps]
            out.nota_professor = ex.professor_note
            out.resultat = ex.result.value
            out.teoria_fitxa = [
                SheetTheoryResponse(
                    id=u.item.id, etiqueta=u.item.label, nom=u.item.name, on=u.used_in, reservada=u.reserved
                )
                for u in opened.sheet_theory
            ]
        return out


class ProfessorTurnResponse(BaseModel):
    t: float
    exercici: str
    alumne: str
    tutor: str
    trace: dict[str, object]

    @classmethod
    def from_entity(cls, turn: TutorTurn, exercise_id: str) -> "ProfessorTurnResponse":
        return cls(
            t=turn.created_at,
            exercici=exercise_id,
            alumne=turn.student_text,
            tutor=turn.tutor_text,
            trace=turn.trace.model_dump(mode="json"),
        )


class TranscriptionResponse(Transcription):
    """The transcription's own contract keys, plus the call that produced it."""

    crida: ModelCall

    @classmethod
    def from_entity(cls, result: TranscriptionResult) -> "TranscriptionResponse":
        return cls(**dict(result.transcription), crida=result.call)


class TurnResponse(BaseModel):
    missatge: str
    referencies: list[TheoryItemResponse]  # the allowed items the reply cites, for the web to link
    progres: ProgressResponse
    # Professors get the full trace; students only {"fallback": ...} (it holds the allowed content and drafts).
    trace: dict[str, object]

    @classmethod
    def from_entity(cls, result: TurnResult, professor: bool, closing: Closing | None) -> "TurnResponse":
        return cls(
            missatge=result.message,
            referencies=[TheoryItemResponse.from_entity(it) for it in result.references],
            progres=ProgressResponse.of(result.exercise, result.trace.state, closing),
            trace=_trace(result.trace, professor),
        )


class PastTurnResponse(BaseModel):
    alumne: str
    missatge: str
    referencies: list[TheoryItemResponse]
    trace: dict[str, object]

    @classmethod
    def from_entity(cls, past: ResumedTurn, professor: bool) -> "PastTurnResponse":
        return cls(
            alumne=past.turn.student_text,
            missatge=past.turn.tutor_text,
            referencies=[TheoryItemResponse.from_entity(it) for it in past.references],
            trace=_trace(past.turn.trace, professor),
        )


class ResumedSessionResponse(BaseModel):
    sessio: SessionResponse
    torns: list[PastTurnResponse]
    en_curs: bool  # the tutor is still answering the last message, which is not in `torns` yet

    @classmethod
    def from_entity(cls, resumed: ResumedSession, professor: bool, closing: Closing | None) -> "ResumedSessionResponse":
        return cls(
            sessio=SessionResponse.from_entity(resumed.opened, professor, closing),
            torns=[PastTurnResponse.from_entity(t, professor) for t in resumed.turns],
            en_curs=resumed.answering,
        )


def _trace(trace: TurnTrace, professor: bool) -> dict[str, object]:
    return trace.model_dump(mode="json") if professor else {"fallback": trace.fallback}
