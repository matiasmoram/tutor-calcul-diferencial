"""A LiteLLM proxy refuses a call over its token budget with a 429. It is not a busy model: waiting a moment does not
help, so it is its own error. The bodies are the ones LiteLLM 1.102.1 sends: its own refusal keeps
`type: budget_exceeded`; one reworded by a callback that answers with an HTTPException arrives as `auth_error`."""

import httpx
import openai
import pytest

from core.shared.llm.client import LLMProviderError, LLMRequest, LLMUsageLimitError, Stage, StageConfig
from core.shared.llm.infra.openai_client import OpenAILLMClient
from core.shared.llm.infra.provider_errors import PROVIDER_BUSY, PROVIDER_UNAVAILABLE

REWORDED = "Token limit for this time slot reached: 3,100 of 3,000 tokens used in the current 10-minute slot."


def _client(status: int, error_type: str, message: str = "Budget has been exceeded!") -> OpenAILLMClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"error": {"message": message, "type": error_type, "param": "None", "code": str(status)}}
        return httpx.Response(status, json=body)

    sdk = openai.AsyncOpenAI(
        api_key="k", max_retries=0, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    return OpenAILLMClient({Stage.REPLY: StageConfig("m", "")}, sdk)


@pytest.mark.parametrize(
    ("error_type", "message"), [("budget_exceeded", "Budget has been exceeded!"), ("auth_error", REWORDED)]
)
async def test_a_budget_refusal_is_a_usage_limit(error_type: str, message: str) -> None:
    with pytest.raises(LLMUsageLimitError) as e:
        await _client(429, error_type, message).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert isinstance(e.value, LLMProviderError) and e.value.error_code == 429
    assert e.value.message != PROVIDER_BUSY
    assert e.value.detail == message


async def test_the_student_never_reads_the_proxys_own_words() -> None:
    with pytest.raises(LLMUsageLimitError) as e:
        await _client(429, "auth_error", REWORDED).structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert "Token limit" not in e.value.message and "3,000" not in e.value.message


async def test_a_rate_limit_of_the_proxy_stays_a_busy_model() -> None:
    with pytest.raises(LLMProviderError) as e:
        await _client(429, "throttling_error").structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert not isinstance(e.value, LLMUsageLimitError) and e.value.message == PROVIDER_BUSY


async def test_a_refused_key_is_not_a_usage_limit() -> None:
    """A blocked or unknown key is also an `auth_error`, but a 401."""
    with pytest.raises(LLMProviderError) as e:
        await _client(401, "auth_error").structured(Stage.REPLY, LLMRequest("sys", "user"))
    assert not isinstance(e.value, LLMUsageLimitError) and e.value.message == PROVIDER_UNAVAILABLE
