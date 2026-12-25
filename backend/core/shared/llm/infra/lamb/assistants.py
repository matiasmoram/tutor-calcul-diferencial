"""Which LAMB assistant answers each call."""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass

GENERAL = "general"  # the assistant without a prompt of its own: the tutor sends it one
_ENTRY = re.compile(r"(?P<name>[a-z_]+)=(?P<id>\d+)(@(?P<prompt>[0-9a-f]+))?")


def model_name(assistant_id: int) -> str:
    return f"lamb_assistant.{assistant_id}"


def fingerprint(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True)
class Assistants:
    """The published assistants, one per system prompt. A call finds its own by the prompt it needs, so an assistant
    that holds an outdated prompt is never used."""

    general: int
    by_name: Mapping[str, tuple[int, str]]  # assistant id, fingerprint of the prompt it holds

    @classmethod
    def parse(cls, text: str) -> "Assistants":
        """`general=12,diagnosis=13@<fingerprint>,...`, as scripts/lamb_assistants.py prints it."""
        general: int | None = None
        by_name: dict[str, tuple[int, str]] = {}
        for entry in text.split(","):
            m = _ENTRY.fullmatch(entry.strip())
            if m is None or (m["prompt"] is None) != (m["name"] == GENERAL):
                raise ValueError(f"LAMB_ASSISTANTS: cannot read {entry.strip()!r}")
            if m["name"] == GENERAL:
                general = int(m["id"])
            else:
                by_name[m["name"]] = (int(m["id"]), m["prompt"])
        if general is None:
            raise ValueError(f"LAMB_ASSISTANTS: the {GENERAL!r} assistant is missing")
        return cls(general, by_name)

    def __str__(self) -> str:
        own = [f"{name}={number}@{prompt}" for name, (number, prompt) in self.by_name.items()]
        return ",".join([f"{GENERAL}={self.general}", *own])

    def holding(self, prompt: str) -> int | None:
        """The assistant whose own system prompt is exactly this one."""
        wanted = fingerprint(prompt)
        return next((number for number, held in self.by_name.values() if held == wanted), None)
