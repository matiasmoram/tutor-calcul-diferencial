from pydantic import BaseModel, Field

from core.quizzes.domain.entities.grading import Answer, StudentCheck
from core.quizzes.domain.entities.statement import Statement
from core.shared.domain.contract import catalan_alias
from core.shared.domain.model_usage import ModelUsage


class AnsweredStatement(BaseModel):
    statement: Statement
    answer: Answer


class IdeaCitation(BaseModel):
    """The grader's claim that the answer contains key idea ``num`` (1-based), with the student's words."""

    num: int
    quote: str = Field(default="", validation_alias=catalan_alias("cita", "quote"))


class GraderEvaluation(BaseModel):
    """The grader's judgement of one answer."""

    ideas: list[IdeaCitation] = Field(default_factory=list, validation_alias=catalan_alias("idees", "ideas"))
    # The student's words that give a counterexample the grader found valid. Empty: none, or not a valid one.
    counterexample: str = Field(default="", validation_alias=catalan_alias("contraexemple", "counterexample"))
    # False: the argument is about something else, however true it may be. Not said: not credited.
    addresses_statement: bool = Field(
        default=False, validation_alias=catalan_alias("tracta_l_afirmacio", "addresses_statement")
    )
    justification: str | None = Field(default=None, validation_alias=catalan_alias("justificacio", "justification"))
    feedback: str = ""


class GradedAnswer(BaseModel):
    evaluation: GraderEvaluation
    call: ModelUsage


class StudentClaims(BaseModel):
    """The concrete computations of one answer, as the transcriber wrote them for sympy."""

    statement_id: str
    checks: list[StudentCheck]
