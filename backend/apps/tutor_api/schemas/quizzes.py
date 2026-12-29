from collections.abc import Mapping

from pydantic import BaseModel, Field, field_validator

from apps.tutor_api.schemas.connections import OnwardResponse
from apps.tutor_api.schemas.course import (
    THEORY_PDF,
    TheoryIndexEntryResponse,
    TheoryItemResponse,
    TopicSectionResponse,
    pdf_url,
)
from apps.tutor_api.schemas.student_text import StudentText, check_text
from core.connections.domain.entities.broken_results import Contradiction, Twist
from core.connections.domain.services.connections import Connections
from core.course.domain.entities.course import Course
from core.quizzes.application.quiz_session_resumer import ResumedQuizSession
from core.quizzes.application.quiz_session_starter import StartedQuizSession
from core.quizzes.application.source_lister import QuizSourceIndex, TopicSources
from core.quizzes.domain.entities.grading import Answer, QuizGrading
from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.values.difficulty import Difficulty


class NewQuizRequest(BaseModel):
    font: StudentText = Field(max_length=20)  # "tema-2" or a result of the notes ("T2.12") as the focus
    dificultat: Difficulty = "normal"
    nova: bool = False
    excepte: StudentText | None = Field(default=None, max_length=40)


class AnswersRequest(BaseModel):
    respostes: list[Answer] = Field(max_length=20)

    @field_validator("respostes")
    @classmethod
    def _student_text(cls, answers: list[Answer]) -> list[Answer]:
        for a in answers:
            check_text(a.statement_id)
            check_text(a.justification)
        return answers


class ContradictionResponse(BaseModel):
    """The result that a false statement twists and, if one sentence can say it, how."""

    id: str
    com: Twist | None


class QuizGradingResponse(QuizGrading):
    """The grading's own contract keys, plus the items of the notes its solutions cite, the result that each statement the
    student got wrong contradicts (`{statement: …}`, when it is known) and where to go next."""

    teoria: dict[str, TheoryItemResponse]
    contradiu: dict[str, ContradictionResponse]
    seguir: OnwardResponse

    @classmethod
    def from_entity(
        cls,
        grading: QuizGrading,
        quiz: Quiz,
        course: Course,
        connections: Connections,
        contradictions: Mapping[str, Contradiction],
    ) -> "QuizGradingResponse":
        """`contradictions`: of the statements of the quiz."""
        broken = {g.id: contradictions[g.id] for g in grading.statements if g.failed and g.id in contradictions}
        onward = connections.after_quiz(quiz.id, quiz.source_id, [c.item for c in broken.values()])
        return cls(
            **dict(grading),
            teoria={
                i: TheoryItemResponse.from_entity(course.theory[i]) for i in quiz.cited_theory() if i in course.theory
            },
            contradiu={k: ContradictionResponse(id=c.item, com=c.twist) for k, c in broken.items()},
            seguir=OnwardResponse.from_entity(onward),
        )


class PublicStatementResponse(BaseModel):
    id: str
    enunciat: str
    concepte: str


class PublicQuizResponse(BaseModel):
    """What the student sees before answering: statements and topic labels, never verdicts or hints."""

    id: str
    font: str
    tema: int
    dificultat: str
    afirmacions: list[PublicStatementResponse]

    @classmethod
    def from_entity(cls, quiz: Quiz) -> "PublicQuizResponse":
        return cls(
            id=quiz.id,
            font=quiz.source_id,
            tema=quiz.topic,
            dificultat=quiz.difficulty,
            afirmacions=[
                PublicStatementResponse(id=s.id, enunciat=s.statement, concepte=s.concept) for s in quiz.statements
            ],
        )


class QuizSessionResponse(BaseModel):
    session_id: str
    questionari: PublicQuizResponse
    generat_ara: bool
    focus: TheoryIndexEntryResponse | None

    @classmethod
    def from_entity(cls, started: StartedQuizSession) -> "QuizSessionResponse":
        focus = started.source.focus
        return cls(
            session_id=started.session.id,
            questionari=PublicQuizResponse.from_entity(started.quiz),
            generat_ara=started.generated_now,
            focus=TheoryIndexEntryResponse.from_entity(focus) if focus else None,
        )


class ResumedQuizSessionResponse(BaseModel):
    """A session the student opened before: the quiz, the hints they used and, once graded, what they answered and
    its grading. Without a grading there are no answers here: the page keeps the unsent ones."""

    session_id: str
    questionari: PublicQuizResponse
    pistes: dict[str, str]
    respostes: list[Answer]
    resultat: QuizGradingResponse | None

    @classmethod
    def from_entity(
        cls,
        resumed: ResumedQuizSession,
        course: Course,
        connections: Connections,
        contradictions: Mapping[str, Contradiction],
    ) -> "ResumedQuizSessionResponse":
        submission = resumed.session.submission
        result = submission and QuizGradingResponse.from_entity(
            submission.result, resumed.quiz, course, connections, contradictions
        )
        return cls(
            session_id=resumed.session.id,
            questionari=PublicQuizResponse.from_entity(resumed.quiz),
            pistes=resumed.hints,
            respostes=submission.answers if submission else [],
            resultat=result,
        )


class HintResponse(BaseModel):
    id: str
    pista: str


class FocusSourceResponse(TheoryIndexEntryResponse):
    disponibles: dict[Difficulty, int]


class TopicSourcesResponse(BaseModel):
    tema: int
    titol: str
    seccions: list[TopicSectionResponse]
    pdf: str
    id: str
    disponibles: dict[Difficulty, int]
    items: list[FocusSourceResponse]

    @classmethod
    def from_entity(cls, t: TopicSources) -> "TopicSourcesResponse":
        return cls(
            tema=t.topic.number,
            titol=t.topic.title,
            seccions=[TopicSectionResponse(id=s.id, titol=s.title) for s in t.topic.sections],
            pdf=pdf_url(THEORY_PDF.format(topic=t.topic.number)),
            id=t.source_id,
            disponibles=dict(t.available),
            items=[
                FocusSourceResponse(
                    **TheoryIndexEntryResponse.from_entity(f.item).model_dump(), disponibles=dict(f.available)
                )
                for f in t.focus
            ],
        )


class QuizSourcesResponse(BaseModel):
    temes: list[TopicSourcesResponse]
    mida: dict[Difficulty, int]

    @classmethod
    def from_entity(cls, index: QuizSourceIndex) -> "QuizSourcesResponse":
        return cls(temes=[TopicSourcesResponse.from_entity(t) for t in index.topics], mida=dict(index.sizes))
