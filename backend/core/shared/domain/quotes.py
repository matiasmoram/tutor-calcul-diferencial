"""Whether the words a model says it copied from a student are really in what the student wrote."""

import re

MIN_QUOTE = 3


def squash(text: str) -> str:
    """The text without what changes when LaTeX is typed again: spacing, `$`, braces, backslashes and case.
    Quotation marks go too: some models wrap what they copy in them."""
    return re.sub(r"[\s$\\{}\"«»“”]+", "", text).lower()


def quote_present(quote: str, text: str, shortest: int = MIN_QUOTE) -> bool:
    squashed = squash(quote)
    return len(squashed) >= shortest and squashed in squash(text)
