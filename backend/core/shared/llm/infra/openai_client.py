from collections.abc import Mapping

import openai

from core.shared.domain.clock import Clock
from core.shared.llm.client import CallMeta, JsonObject, LLMClient, LLMRequest, Stage
from core.shared.llm.infra.openai_chat import ChatEndpoint, Gateway, user_message
from core.shared.llm.infra.stage_configs import StageConfig

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENAI = Gateway("OpenAI")
OPENROUTER = Gateway("OpenRouter")
# LiteLLM's own refusal, or one a proxy callback reworded, which LiteLLM labels as an authentication error. A rate limit
# is a "throttling_error".
LITELLM = Gateway("LiteLLM", frozenset({"budget_exceeded", "auth_error"}), reconnect=True)


class OpenAILLMClient(LLMClient):
    """OpenAI Chat Completions with strict JSON-schema output. Also serves OpenRouter and a LiteLLM proxy."""

    def __init__(
        self,
        stages: Mapping[Stage, StageConfig],
        client: openai.AsyncOpenAI,
        clock: Clock | None = None,
        extra_body: dict[str, object] | None = None,
        gateway: Gateway = OPENAI,
    ) -> None:
        self._stages = stages
        self._endpoint = ChatEndpoint(client, gateway, clock)
        self._extra_body = extra_body

    def model_for(self, stage: Stage) -> str:
        return self._stages[stage].model

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        cfg = self._stages[stage]
        system = request.system
        if request.schema is not None and "json" not in system.lower():
            # Some providers (e.g. Qwen on OpenRouter) reject JSON mode unless the prompt mentions JSON.
            system += "\n\nRespon només amb un objecte JSON que segueixi l'esquema."
        user = f"{request.context}\n\n{request.user}" if request.context else request.user  # cached prefix first
        call: dict[str, object] = {
            "model": cfg.model,
            "max_completion_tokens": cfg.max_tokens,
            "messages": [{"role": "system", "content": system}, user_message(user, request.image)],
        }
        if cfg.effort:  # non-reasoning models reject `reasoning_effort`
            call["reasoning_effort"] = cfg.effort
        if self._extra_body:
            call["extra_body"] = self._extra_body
        if request.schema is not None:
            call["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": f"tutor_{stage}", "strict": True, "schema": request.schema},
            }
        return await self._endpoint.ask(stage, request, call)
