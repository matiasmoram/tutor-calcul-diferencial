"""A provider failure reaches the client as a neutral message: never the provider's text (key fragments, URLs)."""

from collections.abc import Callable

import httpx
import openai
import pytest

from core.shared.llm.client import LLMProviderError, LLMRequest, Stage
from core.shared.llm.infra.openai_client import OpenAILLMClient
from core.shared.llm.infra.provider_errors import PROVIDER_BUSY, PROVIDER_UNAVAILABLE, PROVIDER_UNREACHABLE
from core.shared.llm.infra.stage_configs import StageConfig

SECRET = "sk-place**lder"


async def _failure(handler: Callable[[httpx.Request], httpx.Response]) -> LLMProviderError:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    sdk = openai.AsyncOpenAI(api_key="k", max_retries=0, http_client=http)
    with pytest.raises(LLMProviderError) as caught:
        await OpenAILLMClient({Stage.REPLY: StageConfig("m", "")}, sdk).structured(
            Stage.REPLY, LLMRequest("sys", "user")
        )
    return caught.value


@pytest.mark.parametrize(
    ("status", "message", "code"),
    [(401, PROVIDER_UNAVAILABLE, 503), (500, PROVIDER_UNAVAILABLE, 503), (429, PROVIDER_BUSY, 429)],
)
async def test_provider_status_errors_are_neutral(status: int, message: str, code: int) -> None:
    error = await _failure(
        lambda _: httpx.Response(status, json={"error": {"message": f"Incorrect API key: {SECRET}"}})
    )
    assert (error.message, error.error_code) == (message, code)


async def test_an_unreachable_provider_is_a_neutral_502() -> None:
    def refused(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"no route to {request.url}", request=request)

    error = await _failure(refused)
    assert (error.message, error.error_code) == (PROVIDER_UNREACHABLE, 502)
