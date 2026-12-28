from core.mistakes.domain.ports import MistakeJudge
from core.mistakes.domain.values.llm_outputs import MistakeJudgement
from core.mistakes.domain.values.resolution import ResolutionPart
from core.mistakes.infra import prompts
from core.mistakes.infra.llm_schemas import judgement_schema
from core.shared.domain.model_usage import ModelUsage
from core.shared.llm.client import LLMClient, LLMRequest, Stage


class LLMMistakeJudge(MistakeJudge):
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def judge(
        self, earlier: list[ResolutionPart], clean: ResolutionPart, flawed: list[str], quote: str
    ) -> tuple[MistakeJudgement, ModelUsage]:
        request = LLMRequest(
            system=prompts.JUDGEMENT_SYSTEM,
            user=prompts.judgement_user(earlier, clean, flawed, quote),
            schema=judgement_schema(),
        )
        data, meta = await self._llm.structured(Stage.MISTAKES_JUDGEMENT, request)
        return MistakeJudgement.model_validate(data), meta.usage()
