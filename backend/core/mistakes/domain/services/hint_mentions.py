"""Which paragraphs of the document and which marks of the student a hint names, however it is written."""

import re
from collections import Counter

_NUMBERS = ("un", "dos", "tres", "quatre", "cinc", "sis", "set", "vuit", "nou", "deu")
_ORDINALS = ("primer", "segon", "tercer", "quart", "cinquè", "sisè", "setè", "vuitè", "novè", "desè")
_MARK_ORDINALS = (
    "primera",
    "segona",
    "tercera",
    "quarta",
    "cinquena",
    "sisena",
    "setena",
    "vuitena",
    "novena",
    "desena",
)

_PARAGRAPH = r"(?:par[àa]graf|fragment)"
_NUMBER = rf"(?:\d+|{'|'.join(_NUMBERS[1:])})\b"  # not «un»: «al costat de cada paràgraf un resum»
_BEFORE_NUMBER = r"\s+(?:n[úu]mero\s+|n[úu]m\.\s*|n\.?\s*[º°]\.?\s*|n\.\s*)?\(?\s*"
_NTH = rf"(?:\d+(?:r|n|t|è|e)\b\.?|(?:{'|'.join(_ORDINALS)})\b)"
_NTH_MARK = rf"(?:\d+a\b\.?|(?:{'|'.join(_MARK_ORDINALS)}|[úu]ltima|darrera)\b)"

_LIST = re.compile(
    rf"{_PARAGRAPH}s?{_BEFORE_NUMBER}({_NUMBER}(?:\s*(?:,|-|–|\bi\b|\bo\b|\ba\b|\bal\b)\s*{_NUMBER})*)", re.IGNORECASE
)
_RANGE = re.compile(r"(\d+)\s*(?:-|–|\ba\b|\bal\b)\s*(\d+)")
_NTH_PARAGRAPH = re.compile(rf"\b({_NTH})\s+{_PARAGRAPH}|\b{_PARAGRAPH}\s+({_NTH})", re.IGNORECASE)
_LAST = re.compile(rf"\b(?:[úu]ltim|darrer)\s+{_PARAGRAPH}|\b{_PARAGRAPH}\s+(?:final|[úu]ltim)\b", re.IGNORECASE)
_AGAIN = re.compile(r"\b(?:el|al|del)\s+(\d+)\b", re.IGNORECASE)  # «el paràgraf 3 i el 4»

_MARK_NUMBER = rf"marca{_BEFORE_NUMBER}(\d+)\b"
_MARK = re.compile(rf"\b({_NTH_MARK})\s+marca\b|\b(?:la|teva)\s+{_MARK_NUMBER}", re.IGNORECASE)
_CHOICE = re.compile(
    r"\b(?:queda['’]t|conserv|mant[ée]|esborr|treu|elimin|descart|ratll|oblid)[\w-]*"
    r"(?:\s+(?:amb|només|de|la|teva))*\s+"
    rf"(?:{_NTH_MARK}\s+marca\b|{_MARK_NUMBER}"
    rf"|marca\s+(?:del|al)\s+(?:{_NTH}\s+{_PARAGRAPH}|{_PARAGRAPH}(?:{_BEFORE_NUMBER}{_NUMBER}|\s+{_NTH})))",
    re.IGNORECASE,
)


def mentioned_paragraphs(text: str, part: range) -> Counter[int]:
    """How many times each paragraph is named: by number, in words or by its place in the part."""
    plain = _without_dollars(text)
    named: Counter[int] = Counter()
    for m in _LIST.finditer(plain):
        numbers = re.sub(
            rf"\b(?:{'|'.join(_NUMBERS)})\b", lambda n: str(_NUMBERS.index(n[0].lower()) + 1), m[1], flags=re.I
        )
        listed = {int(n) for n in re.findall(r"\d+", numbers)}
        named.update(listed.union(*(range(int(low), int(high) + 1) for low, high in _RANGE.findall(numbers))))
    for m in _NTH_PARAGRAPH.finditer(plain):
        nth = _place(m[1] or m[2], _ORDINALS)
        named[part[nth - 1] if 1 <= nth <= len(part) and nth not in part else nth] += 1
    named[part[-1]] += len(_LAST.findall(plain))
    if +named:
        named.update(n for n in map(int, _AGAIN.findall(text)) if n in part)
    return +named


def mentioned_marks(text: str, total: int) -> Counter[int]:
    """How many times each mark of the student is named by its place among them, from 1."""
    marks = (m[1] or m[2] for m in _MARK.finditer(_without_dollars(text)))
    return Counter(
        total if mark.lower() in ("última", "ultima", "darrera") else _place(mark, _MARK_ORDINALS) for mark in marks
    )


def chosen_mark(text: str) -> str | None:
    """Where the hint tells the student to keep or to remove one mark in particular."""
    m = _CHOICE.search(_without_dollars(text))
    return m.group() if m else None


def _place(said: str, ordinals: tuple[str, ...]) -> int:
    digits = re.match(r"\d+", said)
    return int(digits.group()) if digits else ordinals.index(said.lower()) + 1


def _without_dollars(text: str) -> str:
    return re.sub(r"\$\s*(\d+)\s*\$", r"\1", text)
