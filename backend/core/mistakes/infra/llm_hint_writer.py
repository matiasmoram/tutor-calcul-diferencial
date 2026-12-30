from core.mistakes.domain.ports import HintWriter
from core.mistakes.domain.values.hint_brief import HintBrief, HintDraft, RejectedHint
from core.mistakes.infra import prompts
from core.mistakes.infra.llm_schemas import hint_schema
from core.shared.llm.client import LLMClient, LLMRequest, Stage


class LLMHintWriter(HintWriter):
    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def write(self, brief: HintBrief, rejected: RejectedHint | None) -> HintDraft:
        request = LLMRequest(system=prompts.HINT_SYSTEM, user=prompts.hint_user(brief, rejected), schema=hint_schema())
        data, _ = await self._llm.structured(Stage.MISTAKES_HINT, request)
        giveaways = data.get("delaten")
        return HintDraft(
            text=str(data.get("pista", "")).strip(),
            giveaways=[str(g) for g in giveaways] if isinstance(giveaways, list) else [],
        )
