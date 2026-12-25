"""Creates, updates and publishes assistants through LAMB's creator API. Not used while the tutor runs: an API key cannot
manage assistants, only the session of a signed-in person can (scripts/lamb_assistants.py)."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

from core.shared.llm.infra.lamb.assistants import GENERAL, Assistants, fingerprint

DESCRIPTION = "Tutor de Càlcul Diferencial. El prompt es manté al codi: no l'editeu aquí."
PROMPT_TEMPLATE = "{user_input}"
PAGE = 100


class LambApiError(Exception):
    pass


@dataclass(frozen=True)
class AssistantSpec:
    """An assistant as the tutor needs it."""

    name: str
    system_prompt: str
    model: str
    reads_images: bool = False  # without the capability LAMB drops the image silently

    def metadata(self) -> dict[str, object]:
        return {
            "connector": "openai",
            "llm": self.model,
            "prompt_processor": "simple_augment",
            "rag_processor": "no_rag",
            "capabilities": {"vision": self.reads_images},
        }


@dataclass(frozen=True)
class PublishedAssistant:
    """An assistant as LAMB holds it."""

    id: int
    full_name: str  # with the number of the account, which LAMB puts before the name when it creates one
    system_prompt: str
    prompt_template: str
    metadata: Mapping[str, object]
    published: bool

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "PublishedAssistant":
        return cls(
            id=data["id"],
            full_name=data["name"],
            system_prompt=data.get("system_prompt") or "",
            prompt_template=data.get("prompt_template") or "",
            metadata=json.loads(data.get("metadata") or "{}"),
            published=bool(data.get("published")),
        )


def differences(spec: AssistantSpec, held: PublishedAssistant | None) -> list[str]:
    """What LAMB has to change to hold `spec`."""
    if held is None:
        return ["missing"]
    found = [key for key, value in spec.metadata().items() if held.metadata.get(key) != value]
    if held.system_prompt != spec.system_prompt:
        found.append("system_prompt")
    if held.prompt_template != PROMPT_TEMPLATE:
        found.append("prompt_template")
    if not held.published:
        found.append("published")
    return found


def assistants(specs: Iterable[AssistantSpec], held: Mapping[str, PublishedAssistant]) -> Assistants:
    """The setting the tutor reads, once LAMB holds every one of `specs`."""
    own = {s.name: (held[s.name].id, fingerprint(s.system_prompt)) for s in specs if s.name != GENERAL}
    return Assistants(held[GENERAL].id, own)


class AssistantManager:
    """The assistants of one account whose name starts with `prefix`; no other is read or changed."""

    def __init__(self, http: httpx.Client, prefix: str) -> None:
        self._http = http
        self._prefix = prefix

    def held(self) -> dict[str, PublishedAssistant]:
        """By their name without the prefix."""
        found: dict[str, PublishedAssistant] = {}
        offset = 0
        while True:
            page = self._call("GET", "get_assistants", params={"limit": PAGE, "offset": offset})
            for listed in page["assistants"]:
                _, _, name = listed["name"].partition("_")
                if name.startswith(self._prefix):
                    data = self._call("GET", f"get_assistant/{listed['id']}")
                    name = name.removeprefix(self._prefix)
                    if name in found:  # LAMB shows assistants of other accounts too: never change a stranger's
                        raise LambApiError(f"two assistants are called {self._prefix}{name}: remove or rename one")
                    found[name] = PublishedAssistant.from_json(data)
            offset += PAGE
            if offset >= page["total_count"]:
                return found

    def save(self, spec: AssistantSpec, held: PublishedAssistant | None) -> None:
        body = {
            "name": held.full_name if held else self._prefix + spec.name,
            "description": DESCRIPTION,
            "system_prompt": spec.system_prompt,
            "prompt_template": PROMPT_TEMPLATE,
            "metadata": json.dumps(spec.metadata()),
            "RAG_Top_k": 3,
            "RAG_collections": "",
        }
        if held is None:
            number = self._call("POST", "create_assistant", json=body)["assistant_id"]
        else:
            number = held.id
            self._call("PUT", f"update_assistant/{number}", json=body)
        self._call("PUT", f"publish/{number}", json={"publish_status": True})

    def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        response = self._http.request(method, f"/creator/assistant/{path}", **kwargs)
        if response.is_error:
            raise LambApiError(f"LAMB {method} {path}: {response.status_code} {response.text[:300]}")
        return response.json()
