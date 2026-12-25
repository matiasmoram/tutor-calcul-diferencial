"""Builds the configured LLM client. Call only from composition roots (apps/, scripts/, test fixtures)."""

from collections.abc import Callable, Mapping

import anthropic
import openai
from google import genai
from google.genai import types

from core.shared.llm.client import LLMClient
from core.shared.llm.infra.anthropic_client import AnthropicLLMClient
from core.shared.llm.infra.gemini_client import GeminiLLMClient
from core.shared.llm.infra.lamb.assistants import Assistants
from core.shared.llm.infra.lamb.client import LambLLMClient
from core.shared.llm.infra.openai_client import LITELLM, OPENROUTER, OPENROUTER_BASE_URL, OpenAILLMClient
from core.shared.llm.infra.stage_configs import stage_configs
from settings import Config, api_key_variable

TIMEOUT_S = 180  # per HTTP request: a hung provider must not block a turn forever
# The OpenAI and Anthropic SDKs retry timeouts, connection errors, 429 and 5xx: one call can take up to
# (1 + MAX_RETRIES) * TIMEOUT_S plus backoff. Gemini retries in GeminiLLMClient (rate limits only, see MAX_WAIT_S).
# The use cases bound the whole operation on top (TurnHandler's TURN_DEADLINE_S).
MAX_RETRIES = 2
PROXY_CONNECT_TIMEOUT_S = 5  # a dead proxy is noticed while connecting

# Stands in for a missing key when the caller allows it: the SDKs refuse to build a client without one. No call is
# made with it: the endpoints that call a model answer 503 first (`ensure_api_key`).
_PLACEHOLDER_KEY = "missing-api-key"


def make_llm_client(config: Config, *, allow_missing_key: bool = False) -> LLMClient:
    """`allow_missing_key`: build the client anyway when the provider's key is not set (a local server that starts
    with a warning). Scripts leave it off and fail at once."""
    variable = api_key_variable(config)
    key = config.api_key(variable) or (_PLACEHOLDER_KEY if allow_missing_key else None)
    # Never left to the SDKs: without a key, OpenAI's would take OPENAI_API_KEY and send it to another company's URL.
    return _BUILDERS[config.LLM_PROVIDER](config, _set(config, variable, key))


def _set(config: Config, variable: str, value: str | None) -> str:
    if not value:
        raise ValueError(f"{variable} is not set (LLM_PROVIDER={config.LLM_PROVIDER})")
    return value


def _openai(config: Config, key: str) -> LLMClient:
    client = openai.AsyncOpenAI(api_key=key, timeout=TIMEOUT_S, max_retries=MAX_RETRIES)
    return OpenAILLMClient(stage_configs(config), client)


def _openrouter(config: Config, key: str) -> LLMClient:
    client = openai.AsyncOpenAI(base_url=OPENROUTER_BASE_URL, api_key=key, timeout=TIMEOUT_S, max_retries=MAX_RETRIES)
    # Only route to providers that honour every parameter sent (the JSON schema, when there is one).
    routing: dict[str, object] = {"provider": {"require_parameters": True}}
    return OpenAILLMClient(stage_configs(config), client, extra_body=routing, gateway=OPENROUTER)


def _litellm(config: Config, key: str) -> LLMClient:
    client = openai.AsyncOpenAI(
        base_url=_set(config, "LITELLM_BASE_URL", config.LITELLM_BASE_URL),
        api_key=key,
        timeout=openai.Timeout(TIMEOUT_S, connect=PROXY_CONNECT_TIMEOUT_S),
        max_retries=0,  # it retries its providers itself, and `LITELLM` a connection to it that breaks
    )
    return OpenAILLMClient(stage_configs(config), client, gateway=LITELLM)


def _lamb(config: Config, key: str) -> LLMClient:
    url = _set(config, "LAMB_BASE_URL", config.LAMB_BASE_URL)
    client = openai.AsyncOpenAI(base_url=url, api_key=key, max_retries=0)  # LambLLMClient sets its limits
    return LambLLMClient(client, Assistants.parse(_set(config, "LAMB_ASSISTANTS", config.LAMB_ASSISTANTS)))


def _gemini(config: Config, key: str) -> LLMClient:
    http_options = types.HttpOptions(timeout=TIMEOUT_S * 1000)  # milliseconds
    return GeminiLLMClient(stage_configs(config), genai.Client(api_key=key, http_options=http_options))


def _anthropic(config: Config, key: str) -> LLMClient:
    client = anthropic.AsyncAnthropic(api_key=key, timeout=TIMEOUT_S, max_retries=MAX_RETRIES)
    return AnthropicLLMClient(stage_configs(config), client)


_BUILDERS: Mapping[str, Callable[[Config, str], LLMClient]] = {
    "anthropic": _anthropic,
    "gemini": _gemini,
    "lamb": _lamb,
    "litellm": _litellm,
    "openai": _openai,
    "openrouter": _openrouter,
}
