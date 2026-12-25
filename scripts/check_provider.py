"""Checks that the configured models answer every kind of call the tutor makes: plain text, strict JSON and images.

    uv run python scripts/check_provider.py

The provider and models come from the environment (.env), as for the server. Meant for a gateway whose models are not
known beforehand (LLM_PROVIDER=litellm): each model is asked once per kind of call its stages make, and code judges the
answer. It checks that the call works, not how good the model is (scripts/eval/ does). Needs no database and sends no
student data. Exit code 1 if any check fails.
"""

import asyncio
import struct
import zlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from dotenv import load_dotenv

from core.shared.llm.client import (
    Image,
    JsonObject,
    LLMClient,
    LLMError,
    LLMQuotaExhaustedError,
    LLMRequest,
    LLMUsageLimitError,
    Stage,
)
from core.shared.llm.infra.factory import make_llm_client
from settings import ROOT_DIR, Config

type Kind = Literal["json", "text", "image"]

# Every other stage asks for strict JSON.
KINDS: Mapping[Stage, Kind] = {Stage.REPLY: "text", Stage.TRANSCRIPTION: "image"}
VERDICTS = ("existeix", "no_existeix")
NUMBER = "42"
SCHEMA: JsonObject = {
    "type": "object",
    "properties": {
        "veredicte": {"type": "string", "enum": list(VERDICTS)},
        "passos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "fet": {"type": "boolean"}},
                "required": ["id", "fet"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["veredicte", "passos"],
    "additionalProperties": False,
}
TEXT_SCHEMA: JsonObject = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Check:
    stage: Stage  # the first stage that makes this kind of call on this model
    model: str
    kind: Kind


@dataclass(frozen=True)
class Outcome:
    check: Check
    problem: str | None  # None: passed
    latency_ms: int = 0
    tokens: int = 0


def plan(model_for: Callable[[Stage], str]) -> list[Check]:
    """One check per model and kind of call, in the order of the stages."""
    seen: dict[tuple[str, Kind], Check] = {}
    for stage in Stage:
        kind = KINDS.get(stage, "json")
        model = model_for(stage)
        seen.setdefault((model, kind), Check(stage, model, kind))
    return list(seen.values())


async def run(llm: LLMClient, checks: list[Check]) -> list[Outcome]:
    return [await _run(llm, check) for check in checks]


async def _run(llm: LLMClient, check: Check) -> Outcome:
    request, problem_of = REQUESTS[check.kind]
    try:
        data, meta = await llm.structured(check.stage, request())
    except (LLMUsageLimitError, LLMQuotaExhaustedError) as e:
        return Outcome(check, f"{type(e).__name__}: {e.detail}")
    except LLMError as e:
        return Outcome(check, f"{type(e).__name__}: {e.message}")
    return Outcome(check, problem_of(data), meta.latency_ms, meta.input_tokens + meta.output_tokens)


def _json_request() -> LLMRequest:
    return LLMRequest(
        system="Ets un corrector. Respon en JSON.",
        context="Problema: estudia si existeix el límit de xy/(x²+y²) a l'origen. Passos: p1, calcular-lo per rectes.",
        user="L'alumne ha vist que per les rectes y=kx el límit depèn de k. Dona el veredicte i l'estat de cada pas.",
        schema=SCHEMA,
    )


def _json_problem(data: JsonObject) -> str | None:
    if data.get("veredicte") not in VERDICTS:
        return f"veredicte fora de l'enum: {data.get('veredicte')!r}"
    steps = data.get("passos")
    if not isinstance(steps, list) or not all(isinstance(s, dict) and set(s) == {"id", "fet"} for s in steps):
        return f"passos no segueix l'esquema: {steps!r}"
    return None


def _text_request() -> LLMRequest:
    return LLMRequest(
        system="Ets un professor de càlcul. Escrius les fórmules en LaTeX entre $...$.",
        user="Escriu en una frase, amb el símbol nabla en LaTeX, que el gradient de f s'anul·la al punt a.",
    )


def _text_problem(data: JsonObject) -> str | None:
    return None if "\nabla" in str(data.get("text")) else f"sense LaTeX: {data.get('text')!r}"


def _image_request() -> LLMRequest:
    return LLMRequest(
        system="Transcrius imatges. Respon en JSON.",
        user="Quin nombre hi ha escrit a la imatge?",
        schema=TEXT_SCHEMA,
        image=Image(number_png(NUMBER), "image/png"),
    )


def _image_problem(data: JsonObject) -> str | None:
    return None if NUMBER in str(data.get("text")) else f"no ha llegit {NUMBER}: {data.get('text')!r}"


REQUESTS: Mapping[Kind, tuple[Callable[[], LLMRequest], Callable[[JsonObject], str | None]]] = {
    "json": (_json_request, _json_problem),
    "text": (_text_request, _text_problem),
    "image": (_image_request, _image_problem),
}

# 3x5 bitmaps of the digits drawn in the test image.
GLYPHS = {"2": ("111", "001", "111", "100", "111"), "4": ("101", "101", "111", "001", "001")}


def number_png(number: str, scale: int = 24) -> bytes:
    """The digits in black on white, as a greyscale PNG (no imaging library needed)."""
    rows = ["0" * (4 * len(number) + 1)]
    rows += ["0" + "0".join(GLYPHS[d][y] for d in number) + "0" for y in range(5)]
    rows.append(rows[0])
    lines = [bytes(0 if bit == "1" else 255 for bit in row for _ in range(scale)) for row in rows]
    pixels = b"".join(b"\x00" + line for line in lines for _ in range(scale))
    header = struct.pack(">IIBBBBB", len(lines[0]), len(rows) * scale, 8, 0, 0, 0, 0)
    chunks = ((b"IHDR", header), (b"IDAT", zlib.compress(pixels)), (b"IEND", b""))
    return b"\x89PNG\r\n\x1a\n" + b"".join(_chunk(name, data) for name, data in chunks)


def _chunk(name: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


def report(outcomes: list[Outcome]) -> Iterator[str]:
    for o in outcomes:
        status = f"FALLA  {o.problem}" if o.problem else f"OK     {o.latency_ms / 1000:.1f} s, {o.tokens} tokens"
        yield f"{o.check.model:32} {o.check.kind:6} {status}"


async def main() -> int:
    load_dotenv(ROOT_DIR / ".env")
    config = Config()
    if config.LLM_PROVIDER == "lamb":  # these prompts are nobody's: every call would test the general assistant only
        raise SystemExit("LLM_PROVIDER=lamb: use scripts/lamb_assistants.py check and scripts/eval/smoke_turn.py")
    llm = make_llm_client(config)
    outcomes = await run(llm, plan(llm.model_for))
    print("\n".join(report(outcomes)))
    return 1 if any(o.problem for o in outcomes) else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
