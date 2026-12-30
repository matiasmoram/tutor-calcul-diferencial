"""The exported record of the practice sessions. What the student did and how it was judged; never the solutions, the
content released to a reply or the prompts."""

from typing import Literal, Self, TypedDict

from pydantic import BaseModel

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_grading import AnnotationResult
from core.mistakes.domain.values.asked_hint import AskedHint
from core.mistakes.domain.values.mistake_work import HintedMistakeWork, MistakeSubmission
from core.quizzes.domain.entities.grading import Answer, StatementGrading
from core.quizzes.domain.entities.quiz_session import QuizSession, QuizSubmission
from core.shared.domain.ownership import SessionOwner
from core.shared.domain.paging import Cursor
from core.tutoring.domain.entities.tutor_turn import TutorTurn
from core.tutoring.domain.values.tutoring_work import TutoringWork


class ExportedSession(BaseModel):
    sessio: str
    alumne: str | None  # the code this tool gave the student; null for an anonymous session
    activitat: str | None
    inici: float


class _Owner(TypedDict):
    alumne: str | None
    activitat: str | None


def _owner(owner: SessionOwner | None) -> _Owner:
    if owner is None:
        return {"alumne": None, "activitat": None}
    return {"alumne": owner.participant_id, "activitat": owner.activity_id}


class ExportedTurn(BaseModel):
    num: int
    t: float
    origen: str
    alumne: str
    tutor: str
    accio: str
    pas: str | None
    nivell_pista: int
    intencio: str
    desorientacio: str
    errors: list[str]
    concepcions: list[str]  # of `errors`, in the course's catalogue
    error_altre: str
    resultat_proposat: str
    resultat_justificat: bool
    fallback: bool
    amb_objeccions: bool  # sent though the guard rejected it, for faults of degree
    esborranys_rebutjats: int
    latencia_ms: int
    tokens: int
    models: list[str]

    @classmethod
    def from_entity(cls, turn: TutorTurn) -> Self:
        trace = turn.trace
        return cls(
            num=turn.number,
            t=turn.created_at,
            origen=turn.origin,
            alumne=turn.student_text,
            tutor=turn.tutor_text,
            accio=trace.plan.action,
            pas=trace.plan.target_step,
            nivell_pista=trace.plan.hint_level,
            intencio=trace.diagnosis.intent,
            desorientacio=trace.diagnosis.disorientation,
            errors=trace.diagnosis.detected_mistakes,
            concepcions=trace.misconceptions,
            error_altre=trace.diagnosis.other_mistake,
            resultat_proposat=trace.diagnosis.proposed_result,
            resultat_justificat=trace.diagnosis.result_justified,
            fallback=trace.fallback,
            amb_objeccions=trace.tolerated is not None,
            esborranys_rebutjats=max(0, len(trace.attempts) - 1),
            latencia_ms=trace.latency_ms,
            tokens=sum(c.input_tokens + c.output_tokens for c in trace.calls),
            models=sorted({c.model for c in trace.calls}),
        )


class ExportedTutorSession(ExportedSession):
    mode: Literal["tutor"] = "tutor"
    darrer: float
    exercici: str
    resolt: bool
    torns: list[ExportedTurn]
    torns_illegibles: int  # turns an older version stored in a shape this one cannot read, left out

    @classmethod
    def from_entity(cls, work: TutoringWork) -> Self:
        session = work.session
        return cls(
            sessio=session.id,
            **_owner(session.owner),
            inici=session.created_at,
            darrer=session.updated_at,
            exercici=session.exercise_id,
            resolt=session.closed,
            torns=[ExportedTurn.from_entity(t) for t in work.turns],
            torns_illegibles=work.unreadable_turns,
        )


class ExportedMistakeSubmission(BaseModel):
    part: int | None  # null: the whole document
    t: float
    pista: bool
    nota: int
    trobats: int
    total: int
    falsos_positius: int
    anotacions: list[Annotation]  # what the student marked and wrote
    resultats: list[AnnotationResult]

    @classmethod
    def from_entity(cls, submission: MistakeSubmission) -> Self:
        grading = submission.grading
        return cls(
            part=submission.part,
            t=submission.at,
            pista=submission.hint_used,
            nota=grading.score,
            trobats=grading.found,
            total=grading.total,
            falsos_positius=grading.false_positives,
            anotacions=submission.annotations,
            resultats=grading.annotations,
        )


class ExportedHint(BaseModel):
    part: int
    t: float
    anotacions: list[Annotation]  # what the student had marked and written when they asked
    missatge: str
    pista: str
    viva: bool  # written for that work; false: the hint stored in the document

    @classmethod
    def from_entity(cls, hint: AskedHint) -> Self:
        return cls(
            part=hint.part, t=hint.at, anotacions=hint.marks, missatge=hint.message, pista=hint.text, viva=hint.live
        )


class ExportedMistakeSession(ExportedSession):
    mode: Literal["errades"] = "errades"
    font: str
    font_id: str
    document: str
    dificultat: str
    format: str
    pistes: list[int]  # the parts that score less for having asked
    pistes_donades: list[ExportedHint]
    lliuraments: list[ExportedMistakeSubmission]

    @classmethod
    def from_entity(cls, work: HintedMistakeWork) -> Self:
        session = work.session
        return cls(
            sessio=session.id,
            **_owner(session.owner),
            inici=session.created_at,
            font=session.source_kind,
            font_id=session.source_id,
            document=session.exercise_id,
            dificultat=session.difficulty,
            format=session.layout,
            pistes=session.hinted_parts,
            pistes_donades=[ExportedHint.from_entity(h) for h in work.hints],
            lliuraments=[ExportedMistakeSubmission.from_entity(s) for s in work.submissions],
        )


class ExportedAnswer(BaseModel):
    id: str
    resposta: str
    veredicte: str
    encert: bool
    justificacio: str  # what the student wrote
    avaluacio: str  # how it was judged
    idees_presents: list[int]
    pista_usada: bool
    punts: float

    @classmethod
    def from_entity(cls, graded: StatementGrading, answer: Answer | None) -> Self:
        return cls(
            id=graded.id,
            resposta=graded.answer,
            veredicte=graded.verdict,
            encert=graded.correct,
            justificacio=answer.justification if answer else "",
            avaluacio=graded.justification,
            idees_presents=graded.ideas_present,
            pista_usada=graded.hint_used,
            punts=graded.points,
        )


class ExportedQuizSubmission(BaseModel):
    t: float
    nota: int
    encerts: int
    total: int
    respostes: list[ExportedAnswer]

    @classmethod
    def from_entity(cls, submission: QuizSubmission) -> Self:
        answers = {a.statement_id: a for a in submission.answers}
        result = submission.result
        return cls(
            t=submission.created_at,
            nota=result.grade,
            encerts=result.correct,
            total=result.total,
            respostes=[ExportedAnswer.from_entity(g, answers.get(g.id)) for g in result.statements],
        )


class ExportedQuizSession(ExportedSession):
    mode: Literal["afirmacions"] = "afirmacions"
    font_id: str
    questionari: str
    dificultat: str
    pistes: list[str]
    lliurament: ExportedQuizSubmission | None

    @classmethod
    def from_entity(cls, session: QuizSession) -> Self:
        return cls(
            sessio=session.id,
            **_owner(session.owner),
            inici=session.created_at,
            font_id=session.source_id,
            questionari=session.quiz_id,
            dificultat=session.difficulty,
            pistes=session.hints_used,
            lliurament=ExportedQuizSubmission.from_entity(session.submission) if session.submission else None,
        )


class ExportPage[T: ExportedSession](BaseModel):
    sessions: list[T]
    seguent: str | None  # pass it as `despres` for the next page; null on the last one

    @classmethod
    def of(cls, sessions: list[T], following: Cursor | None) -> Self:
        return cls(sessions=sessions, seguent=str(following) if following else None)
