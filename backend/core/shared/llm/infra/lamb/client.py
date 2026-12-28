import json
from collections.abc import Mapping
from typing import Any, cast

import jsonschema
import openai
from loguru import logger

from core.shared.domain.clock import Clock
from core.shared.llm.client import (
    CallMeta,
    JsonObject,
    LLMClient,
    LLMRequest,
    MalformedOutputError,
    Stage,
    billed,
)
from core.shared.llm.infra.lamb import json_repair
from core.shared.llm.infra.lamb.assistants import Assistants, model_name
from core.shared.llm.infra.openai_chat import ChatEndpoint, Gateway, user_message

# LAMB drops `max_completion_tokens`, so only time stops a model stuck in a loop, and a call that runs out of it is not
# made again. The slowest answer to a student measured was 15 s; the generation stages write whole documents.
STUDENT_TIMEOUT_S = 60
GENERATION_TIMEOUT_S = 180
CONNECT_TIMEOUT_S = 5
GENERATION_STAGES = frozenset(
    {
        Stage.MISTAKES_GENERATION,
        Stage.MISTAKES_VERIFICATION,
        Stage.MISTAKES_JUDGEMENT,
        Stage.QUIZ_GENERATION,
        Stage.QUIZ_VERIFICATION,
        Stage.QUIZ_AUDIT,
    }
)
JSON_INSTRUCTIONS = (
    "FORMAT DE LA RESPOSTA. Respon NOMÉS amb un objecte JSON vàlid (sense ```) que compleixi aquest JSON Schema: totes "
    "les claus de `required`, cap clau més, i els valors dels `enum` literals. Dins de les cadenes, escriu doblada cada "
    'barra invertida de LaTeX (\\\\frac) i amb barra cada cometa doble (\\").\n'
)
JSON_REMINDER = (
    "(Respon només amb l'objecte JSON. Dins de les cadenes, dobla les barres invertides de LaTeX i escapa les cometes "
    "dobles.)"
)


def _error_object(body: object) -> Mapping[str, object]:
    """LAMB nests the error under `detail`, where the SDK does not look for it."""
    match body:
        case {"detail": {"error": dict(error)}}:
            return error
    return {}


LAMB = Gateway("LAMB", frozenset({"quota_exceeded"}), _error_object, reconnect=True, loads=json_repair.loads)


class LambLLMClient(LLMClient):
    """LAMB's published assistants, through its OpenAI-compatible endpoint.

    LAMB passes on the messages and nothing else: `response_format`, `reasoning_effort` and `max_completion_tokens` are
    ignored (or refused, in later versions). So the JSON schema travels in a message, the answer is checked against it
    here, and the time of a call is bounded instead of its tokens.

    Each system prompt has its own assistant, which holds it. A prompt no assistant holds (edited here and not yet
    synchronised) goes to the general one as a system message, so the tutor never runs on an outdated prompt."""

    def __init__(self, client: openai.AsyncOpenAI, assistants: Assistants, clock: Clock | None = None) -> None:
        self._endpoint = ChatEndpoint(client, LAMB, clock)
        self._assistants = assistants

    def model_for(self, stage: Stage) -> str:
        return "lamb"  # the assistant depends on the prompt, and its model is chosen in LAMB

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        assistant = self._assistants.holding(request.system)
        if assistant is None:
            logger.warning("LAMB: no assistant holds the prompt of this {} call; sending it to the general one", stage)
        seconds = GENERATION_TIMEOUT_S if stage in GENERATION_STAGES else STUDENT_TIMEOUT_S
        call: dict[str, object] = {
            "model": model_name(self._assistants.general if assistant is None else assistant),
            "messages": _messages(request, with_prompt=assistant is None),
            "timeout": openai.Timeout(seconds, connect=CONNECT_TIMEOUT_S),
        }
        data, meta = await self._endpoint.ask(stage, request, call)
        if request.schema is not None:
            with billed(meta):
                _check_schema(stage, data, request.schema)
        return data, meta


def _messages(request: LLMRequest, *, with_prompt: bool) -> list[dict[str, object]]:
    """What is fixed goes in system messages: measured on LAMB, the provider's prompt cache is only reused up to the last
    one. The same text in a user message is written to the cache on every call and never read. Nothing the student wrote
    goes in them (`context` is the authored sheet and theory)."""
    fixed = [request.context] if request.context else []
    user = request.user
    if request.schema is not None:
        fixed.append(JSON_INSTRUCTIONS + json.dumps(request.schema, ensure_ascii=False))
        user = f"{user}\n\n{JSON_REMINDER}"
    system = [request.system] if with_prompt else []
    if fixed:
        system.append("\n\n".join(fixed))
    return [*({"role": "system", "content": text} for text in system), user_message(user, request.image)]


def _check_schema(stage: Stage, data: JsonObject, schema: JsonObject) -> None:
    """LAMB does not enforce it."""
    problem = next(jsonschema.Draft202012Validator(schema).iter_errors(cast(Any, data)), None)
    if problem is not None:
        raise MalformedOutputError(
            f"{stage}: the answer breaks its schema at {problem.json_path}", answer=json.dumps(data, ensure_ascii=False)
        )
