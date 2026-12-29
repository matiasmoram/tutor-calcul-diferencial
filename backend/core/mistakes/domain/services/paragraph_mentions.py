import re

_NUMBERS = ("un", "dos", "tres", "quatre", "cinc", "sis", "set", "vuit", "nou", "deu")
_ORDINALS = ("primer", "segon", "tercer", "quart", "cinquè", "sisè", "setè", "vuitè", "novè", "desè")
_NUMBER = rf"(?:\d+|{'|'.join(_NUMBERS[1:])})\b"  # not «un»: «al costat de cada paràgraf un resum»
_LIST = re.compile(
    rf"par[àa]grafs?\s+(?:n[úu]mero\s+|n[úu]m\.\s*|n\.\s*)?({_NUMBER}(?:\s*(?:,|-|–|\bi\b|\bo\b|\ba\b|\bal\b)\s*{_NUMBER})*)",
    re.IGNORECASE,
)
_RANGE = re.compile(r"(\d+)\s*(?:-|–|\ba\b|\bal\b)\s*(\d+)")
_NTH = re.compile(rf"\b(?:(\d+)(?:r|n|t|è|e)|({'|'.join(_ORDINALS)}))\s+par[àa]graf", re.IGNORECASE)
_LAST = re.compile(r"\b[úu]ltim\s+par[àa]graf|\bpar[àa]graf\s+(?:final|[úu]ltim)\b", re.IGNORECASE)


def mentioned_paragraphs(text: str, part: range) -> set[int]:
    """The paragraphs of the document that a hint names, by number, in words or by their place in the part."""
    plain = re.sub(r"\$\s*(\d+)\s*\$", r"\1", text)
    named: set[int] = set()
    for m in _LIST.finditer(plain):
        numbers = re.sub(
            rf"\b(?:{'|'.join(_NUMBERS)})\b", lambda n: str(_NUMBERS.index(n[0].lower()) + 1), m[1], flags=re.I
        )
        named.update(int(n) for n in re.findall(r"\d+", numbers))
        named.update(n for low, high in _RANGE.findall(numbers) for n in range(int(low), int(high) + 1))
    for m in _NTH.finditer(plain):
        nth = int(m[1]) if m[1] else _ORDINALS.index(m[2].lower()) + 1
        named.add(part[nth - 1] if 1 <= nth <= len(part) and nth not in part else nth)
    if _LAST.search(plain):
        named.add(part[-1])
    return named
