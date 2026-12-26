from typing import Self

from pydantic import BaseModel, ConfigDict

from core.quizzes.domain.entities.grading import QuizGrading
from core.quizzes.domain.values.quiz_id import QuizId
from core.shared.domain.ids import ParticipantId


class JudgedAnswer(BaseModel):
    model_config = ConfigDict(frozen=True)

    statement_id: str
    correct: bool
    justified: bool  # right, and for the right reason


class GradedQuiz(BaseModel):
    model_config = ConfigDict(frozen=True)

    grade: int
    answers: list[JudgedAnswer]

    @classmethod
    def of(cls, grading: QuizGrading) -> Self:
        return cls(
            grade=grading.grade,
            answers=[
                JudgedAnswer(
                    statement_id=s.id, correct=s.correct, justified=s.correct and s.justification == "correcta"
                )
                for s in grading.statements
            ],
        )


class QuizPractice(BaseModel):
    """What the statistics need of a session: how it was graded, without what the student wrote."""

    model_config = ConfigDict(frozen=True)

    source_id: str
    quiz_id: QuizId
    participant_id: ParticipantId | None
    opened_at: float
    graded: GradedQuiz | None  # None: not handed in
