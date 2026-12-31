"""JSON written by a model without strict decoding (LAMB cannot ask for it): what can be read without guessing.

What the parser refuses is read a second time with two corrections, LaTeX whose backslashes were not doubled and
characters outside any string that fit nowhere. Anything with two readings is refused, and the model is asked again. The
caller still has to check the result against its schema."""

import json
import re

from core.shared.math.latex_vocabulary import KNOWN_COMMANDS

MAX_DROPPED = 3

# A backslash and what it could start, in the order they have to be tried.
_BACKSLASH = re.compile(
    r"""\\(?:
        (?P<row>\\\\\\)  # four: a matrix's row break, well doubled
      | (?P<pair>\\)(?P<name>[A-Za-z]*)(?=(?P<next>.?))
      | (?P<unicode>u[0-9a-fA-F]{4})
      | (?P<command>[A-Za-z]+)
      | (?P<sign>.)
    )""",
    re.VERBOSE | re.DOTALL,
)
_SIGNS = frozenset("{},;:!|%_&#$()[]")  # "\\{" or "\\(", doubled as it should be
_ROWS = re.compile(r"begin\{|substack")  # where "\\" ends a row, and any sign may start the next one
# After a lone backslash elsewhere, "\ni $x=0$" is a command or a new line that starts with "i".
_LIKE_A_NEW_LINE = frozenset({"ne", "ni", "nu"})
# What can be dropped where the parser stops: a bracket where none fits (`"…"}]},{` for `"…"]},{`), a comma before a
# closing bracket, or a run of characters outside any string (`"teoria":[]xyz}`).
_STRAY = re.compile(r"""[}\],]|[^\s"{}\[\],:]+""")
# The decoder's errors after a complete value, so outside any string (an "Invalid \\escape" is inside one).
_BETWEEN_VALUES = (
    "Expecting ',' delimiter",
    "Illegal trailing comma before end of object",
    "Illegal trailing comma before end of array",
)


def loads(text: str) -> object:
    """json.loads, and a second reading of what it refuses. Raises json.JSONDecodeError if that is not enough."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return _without_strays(_double_backslashes(text))


def _double_backslashes(text: str) -> str:
    """The text with its LaTeX backslashes doubled, if the model forgot to: some backslash starts no JSON escape. Text
    with two readings is left alone to be refused: a "\\\\" that may be a row break, which JSON would read as one
    backslash, or a "\\n" that may be a new line."""
    tokens = list(_BACKSLASH.finditer(text))
    if not any(_is_lone(m) for m in tokens) or any(_has_two_readings(m) for m in tokens):
        return text
    return _BACKSLASH.sub(lambda m: "\\" + m[0] if _is_lone(m) or m["command"] in KNOWN_COMMANDS else m[0], text)


def _is_lone(m: re.Match[str]) -> bool:
    """A backslash JSON does not allow there: it can only be a literal one."""
    if m["command"]:
        return m["command"][0] not in "bfnrt"
    return m["sign"] is not None and m["sign"] not in '"/'


def _has_two_readings(m: re.Match[str]) -> bool:
    if m["command"]:
        return m["command"] in _LIKE_A_NEW_LINE
    return m["pair"] is not None and not _is_doubled(m)


def _is_doubled(m: re.Match[str]) -> bool:
    """Whether a "\\\\" can only be a command's own backslash, well doubled. Where there are rows a sign may start the
    next one ("\\\\&=y", "\\\\(a+b)")."""
    if m["name"]:
        return len(m["name"]) > 1 and m["name"] in KNOWN_COMMANDS
    return m["next"] in _SIGNS and not _ROWS.search(m.string)


def _without_strays(text: str) -> object:
    """Drops what fits nowhere. Never data: a character stuck to a number or a word could be part of it, and what comes
    after the object could be the rest of a list closed too soon."""
    for _ in range(MAX_DROPPED):
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            before, rest = text[: e.pos], text[e.pos :]
            if e.msg == "Extra data" and before.rstrip().endswith("}") and not re.search(r'[{\[":,]', rest):
                return json.loads(before)
            stray = _STRAY.match(rest) if e.msg in _BETWEEN_VALUES else None
            if stray is None or not (stray[0] in "}]," or before.rstrip().endswith(('"', "]", "}"))):
                raise
            text = before + rest[stray.end() :]
    return json.loads(text)
