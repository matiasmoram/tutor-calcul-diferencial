"""From the text a model wrote to the data the port promises: JSON, or prose, that is safe to store and to render."""

import json
import re
from collections.abc import Callable

from core.shared.domain.text import UNSTORABLE
from core.shared.llm.client import JsonObject, MalformedOutputError

# A model that writes "\\frac" unescaped inside a JSON string gets "\f" (form feed) + "rac" back; the same
# happens with \b, \t, \r, and \n before a letter ("\\neq" -> newline + "eq"). These characters never appear
# in legitimate tutor text, so they are mapped back to the LaTeX backslash.
_JSON_ESCAPES = {"\b": "\\b", "\f": "\\f", "\t": "\\t", "\r": "\\r"}
_FORMULA = re.compile(r"\$\$.*?\$\$|\$[^$]*\$", re.DOTALL)
# A display formula is often laid out in lines, so there a newline counts as damage only before the rest of a command
# that nothing else begins with: "$$\nu = 1$$" may be a line that starts with u.
_INLINE_NEWLINE = re.compile(r"\n(?=[a-zA-Z])")
_DISPLAY_NEWLINE = re.compile(r"\n(?=(?:abla|eq|eg|otin|exists|subseteq)(?![a-zA-Z]))")


def _repair_newlines(formula: re.Match[str]) -> str:
    damage = _DISPLAY_NEWLINE if formula[0].startswith("$$") else _INLINE_NEWLINE
    return damage.sub(r"\\n", formula[0])


def repair_latex[T](value: T) -> T:
    """Undo JSON-escape damage to LaTeX in every string of a structured output."""
    if isinstance(value, str):
        repaired = value
        for ch, rep in _JSON_ESCAPES.items():
            repaired = repaired.replace(ch, rep)
        return _FORMULA.sub(_repair_newlines, repaired)  # type: ignore[return-value]
    if isinstance(value, list):
        return [repair_latex(v) for v in value]  # type: ignore[return-value]
    if isinstance(value, dict):
        return {k: repair_latex(v) for k, v in value.items()}  # type: ignore[return-value]
    return value


def _check_text(stage: str, value: object, answer: str) -> None:
    """A NUL in model text comes from a corrupted escape: the text around it is already broken. In structured output
    repair_latex has turned tab, carriage return, backspace and form feed back into LaTeX before this check, so only
    newlines remain below U+0020 there; in plain text a tab or a carriage return is what the model meant."""
    if isinstance(value, str):
        if m := UNSTORABLE.search(value):
            raise MalformedOutputError(f"{stage}: character U+{ord(m.group()):04X} in the model's output", answer)
    elif isinstance(value, list):
        for v in value:
            _check_text(stage, v, answer)
    elif isinstance(value, dict):
        for v in value.values():
            _check_text(stage, v, answer)


def parse_json(stage: str, text: str, loads: Callable[[str], object] = json.loads) -> JsonObject:
    """Invalid JSON from a provider is an LLMError, so every caller's fail-closed path handles it. `loads` raises
    json.JSONDecodeError for what it cannot read."""
    try:
        data = loads(text)
    except json.JSONDecodeError as e:
        raise MalformedOutputError(f"{stage}: invalid JSON from the model ({e})", text) from e
    if not isinstance(data, dict):
        raise MalformedOutputError(f"{stage}: expected a JSON object, got {type(data).__name__}", text)
    data = repair_latex(data)
    _check_text(stage, data, text)
    return data


def plain_text(stage: str, text: str) -> JsonObject:
    """A plain-text answer, held to the same rule as structured output; never JSON, so there is no escape damage to
    repair."""
    _check_text(stage, text, text)
    return {"text": text}
