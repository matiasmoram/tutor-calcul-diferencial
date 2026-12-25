"""The exact call that reaches an OpenAI-compatible provider, and the answer that cannot be read."""

import json

import httpx
import openai
import pytest

from core.shared.llm.client import Image, LLMError, LLMRequest, MalformedOutputError, Stage
from core.shared.llm.infra.openai_client import OpenAILLMClient
from core.shared.llm.infra.stage_configs import StageConfig

SCHEMA: dict[str, object] = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
STAGES = {
    Stage.DIAGNOSIS: StageConfig("strong", "medium", max_tokens=3000),
    Stage.REPLY: StageConfig("fast", "", max_tokens=1500),
}


def _client(
    sent: list[dict], content: str = "{}", choices: bool = True, extra: dict[str, object] | None = None
) -> OpenAILLMClient:
    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        choice = {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}
        usage = {
            "prompt_tokens": 90,
            "completion_tokens": 7,
            "total_tokens": 97,
            "prompt_tokens_details": {"cached_tokens": 64},
        }
        body = {"id": "x", "object": "chat.completion", "created": 1, "model": "m", "usage": usage}
        return httpx.Response(200, json=body | {"choices": [choice] if choices else []})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenAILLMClient(STAGES, openai.AsyncOpenAI(api_key="k", max_retries=0, http_client=http), extra_body=extra)


async def test_a_structured_call_with_an_image() -> None:
    sent: list[dict] = []
    request = LLMRequest("Respon en JSON.", "pregunta", SCHEMA, Image(b"png", "image/png"), context="fitxa")
    _, meta = await _client(sent, extra={"provider": {"require_parameters": True}}).structured(Stage.DIAGNOSIS, request)
    assert sent == [
        {
            "model": "strong",
            "max_completion_tokens": 3000,
            "reasoning_effort": "medium",
            "messages": [
                {"role": "system", "content": "Respon en JSON."},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "fitxa\n\npregunta"},
                        {"type": "image_url", "image_url": {"url": "data:image/png;base64,cG5n", "detail": "high"}},
                    ],
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "tutor_diagnosis", "strict": True, "schema": SCHEMA},
            },
            "provider": {"require_parameters": True},
        }
    ]
    assert (meta.model, meta.input_tokens, meta.output_tokens, meta.cached_tokens) == ("strong", 90, 7, 64)


async def test_a_plain_text_call_without_effort() -> None:
    sent: list[dict] = []
    data, _ = await _client(sent, "Hola").structured(Stage.REPLY, LLMRequest("Ets el tutor.", "pregunta"))
    assert data == {"text": "Hola"}
    messages = [{"role": "system", "content": "Ets el tutor."}, {"role": "user", "content": "pregunta"}]
    assert sent == [{"model": "fast", "max_completion_tokens": 1500, "messages": messages}]


async def test_an_answer_without_choices_is_a_billed_failure() -> None:
    with pytest.raises(LLMError, match="without choices") as e:
        await _client([], choices=False).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert e.value.meta is not None and e.value.meta.input_tokens == 90


async def test_an_answer_that_is_not_json_is_refused_and_not_repaired() -> None:
    """The provider decodes strictly: broken JSON was cut short or is a fault, not a slip of the model."""
    with pytest.raises(MalformedOutputError):
        await _client([], '{"a": "x"}}').structured(Stage.DIAGNOSIS, LLMRequest("sys", "user", SCHEMA))
