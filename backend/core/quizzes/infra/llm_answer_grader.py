from collections.abc import Sequence

from core.course.domain.entities.theory_item import TheoryItem
from core.quizzes.domain.ports import AnswerGrader
from core.quizzes.domain.values.grading_inputs import AnsweredStatement, GradedAnswer, GraderEvaluation, IdeaCitation
from core.quizzes.infra.llm_outputs import objects, parse_all
from core.quizzes.infra.llm_schemas import grading_schema
from core.quizzes.infra.prompts import GRADING_SYSTEM, grading_request, grading_theory_context
from core.shared.llm.client import LLMClient, LLMRequest, Stage


class LLMAnswerGrader(AnswerGrader):
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def grade(self, answered: AnsweredStatement, theory: Sequence[TheoryItem]) -> GradedAnswer:
        data, meta = await self._llm.structured(
            Stage.QUIZ_GRADING,
            LLMRequest(
                system=GRADING_SYSTEM,
                user=grading_request(answered),
                schema=grading_schema(len(answered.statement.key_ideas)),
                context=grading_theory_context(theory),
            ),
        )
        return GradedAnswer(
            evaluation=GraderEvaluation(
                ideas=parse_all(
                    IdeaCitation, [i for i in objects(data, "idees") if _integer(i.get("num"))], Stage.QUIZ_GRADING
                ),
                counterexample=_text(data.get("contraexemple")) or "",
                addresses_statement=data.get("tracta_l_afirmacio") is True,
                justification=_text(data.get("justificacio")),
                feedback=str(data.get("feedback", "")),
            ),
            call=meta.usage(),
        )


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _integer(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
