"""What code can check of a hint before the student reads it: that it can be read, that it does not give the answer and
that it is not one they already have. Problems are Catalan: they go back to the writer as the reasons of a rejection."""

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from difflib import SequenceMatcher

from core.mistakes.domain.services.generation_checks import INTERNAL_CODE, INTERNAL_CODE_MESSAGE, unknown_message
from core.mistakes.domain.services.hint_mentions import chosen_mark, mentioned_marks, mentioned_paragraphs
from core.mistakes.domain.values.hint_brief import HintBrief, HintDraft
from core.shared.math.latex_cas import literal_tokens
from core.shared.math.latex_vocabulary import dollars_balanced, unknown_commands

MAX_SENTENCES = 3
MAX_LENGTH = 450
SAME_HINT = 0.8  # how alike two hints are, from 0 to 1, when the second one says nothing new
# This many words in a row, a formula being one, are a copy and not a coincidence.
COPIED_WORDS = 5
COPIED_WORDS_OF_QUOTE = 4
ROOT = 6  # letters of a word that its other forms share

_FORMULA = re.compile(r"\$[^$]*\$")
_WORD = re.compile(r"\$[^$]*\$|\w+")
_SENTENCE_END = re.compile(r"[.!?…]+[»\")]*(?=\s|$)")
_SYMBOL = re.compile(r"\\mathbb\{\w\}(?:\^\w)?|\\[A-Za-z]+|\S")  # $\mathbb{R}^2$ is one
_NOTATION = re.compile(r"\\(?:var)?epsilon>0|\\delta>0")
_CITED = re.compile(r"«([^»]+)»|\"([^\"]+)\"|“([^”]+)”")
_VERDICT = re.compile(
    r"\bl['’]error (?:és|està|es troba|rau|consisteix)\b"
    r"|\b(?:hauria|caldria|cal|ha) (?:de )?(?:dir|posar|escriure)(?:-hi|-se)?:? [«“\"$]"
    r"|\b(?:has (?:encertat|trobat|marcat bé)|aquí (?:no )?hi ha l['’]?(?:cap )?error)\b"
    r"|\b(?:aquest|el) (?:lloc|tros) (?:no )?és (?:el )?(?:correcte|bo|encertat|erroni)\b"
    r"|\bla (?:marca )?(?:bona|correcta|encertada) és\b",
    re.IGNORECASE,
)


def draft_problems(draft: HintDraft, brief: HintBrief) -> list[str]:
    """Empty when what the model wrote can be shown."""
    if not any(g.strip() for g in draft.giveaways):
        return ["falta la llista «delaten»: què diria a l'alumne on és l'error o en què falla"]
    return [*hint_problems(draft.text, brief), *_naming(draft, brief)]


def hint_problems(text: str, brief: HintBrief) -> list[str]:
    """The same for any hint, the stored one included."""
    if not text.strip():
        return ["la pista és buida"]
    return [*_unreadable(text), *_giving_away(text, brief), *_repeated(text, brief)]


def _unreadable(text: str) -> list[str]:
    problems: list[str] = []
    sentences = len(_SENTENCE_END.findall(_FORMULA.sub("X", text)))
    if sentences > MAX_SENTENCES or len(text) > MAX_LENGTH:
        problems.append(f"és massa llarga: com a molt {MAX_SENTENCES} frases curtes")
    if not dollars_balanced(text) or "$$" in text:
        problems.append("les fórmules han d'anar entre $...$, ben tancades i mai entre $$...$$")
    if unknown := unknown_commands(text):
        problems.append(unknown_message(unknown))
    if INTERNAL_CODE.search(text):
        problems.append(INTERNAL_CODE_MESSAGE)
    return problems


def _giving_away(text: str, brief: HintBrief) -> list[str]:
    """The error's place, unless the student has found it, and its reason, unless they have written it."""
    problems: list[str] = []
    mistake, own = brief.mistake, _own_words(brief)
    if verdict := (m.group() if (m := _VERDICT.search(text)) else chosen_mark(text)):
        problems.append(f"diu on és l'error o si l'alumne l'ha encertat («{verdict}»)")
    if formulas := _shared_formulas(text, [mistake.explanation, mistake.correction], [*brief.view.fragments, *own]):
        problems.append(f"dona fórmules o dades de l'explicació de l'error: {_listed(formulas)}")
    known = _runs_of([*brief.view.fragments, *own], COPIED_WORDS)
    if _runs(text, COPIED_WORDS) & _runs_of([mistake.explanation, mistake.correction], COPIED_WORDS) - known:
        problems.append("copia l'explicació o la correcció de l'error")
    return problems if _has_found_it(brief) or not _is_hidden(brief) else [*problems, *_pointing(text, brief, own)]


def _pointing(text: str, brief: HintBrief, own: list[str]) -> list[str]:
    problems: list[str] = []
    quote, around = brief.mistake.quote, [*_without_quote(brief), *own]
    if formulas := _shared_formulas(text, [quote], around):
        problems.append(f"assenyala el lloc de l'error amb una fórmula que només surt allà: {_listed(formulas)}")
    copied = _runs(text, COPIED_WORDS_OF_QUOTE) & _runs(quote, COPIED_WORDS_OF_QUOTE)
    if copied - _runs_of(around, COPIED_WORDS_OF_QUOTE) or _cites_quote(text, quote, around):
        problems.append("cita la frase de l'error, que l'alumne no ha marcat")
    marked = {m.fragment for m in brief.marks}
    paragraphs = mentioned_paragraphs(text, brief.view.annotatable)
    marks = mentioned_marks(text, len(brief.marks))
    on_error = [i for i, m in enumerate(brief.marks, start=1) if m.overlapping]
    if paragraphs.keys() - marked and _singles_out(paragraphs, brief.view.annotatable):
        problems.append("envia l'alumne a un paràgraf que no ha marcat")
    elif (paragraphs[brief.mistake.fragment] and _singles_out(paragraphs, marked)) or (
        any(marks[i] for i in on_error) and _singles_out(marks, range(1, len(brief.marks) + 1))
    ):
        problems.append("tria una de les marques de l'alumne, la de l'error")
    return problems


def _singles_out(named: Counter[int], among: Iterable[int]) -> bool:
    """Not all of them are named, or some more than others: «els paràgrafs 3 i 4, sobretot el 3»."""
    return len({named[n] for n in among}) > 1


def _has_found_it(brief: HintBrief) -> bool:
    """Every mark is on the error. One among several is no finding: which one it is is still a secret."""
    return bool(brief.marks) and all(m.overlapping for m in brief.marks)


def _own_words(brief: HintBrief) -> list[str]:
    """What the student has written, without the text of the document they may have pasted in it."""
    pasted = _runs_of(brief.view.fragments, COPIED_WORDS_OF_QUOTE)
    own: list[str] = []
    for text in brief.student_words:
        words = _WORD.findall(text)
        keys = [re.sub(r"\s+", "", word.lower()) for word in words]
        copied = {
            k
            for i in range(len(keys) - COPIED_WORDS_OF_QUOTE + 1)
            if tuple(keys[i : i + COPIED_WORDS_OF_QUOTE]) in pasted
            for k in range(i, i + COPIED_WORDS_OF_QUOTE)
        }
        own.append(" ".join("." if k in copied else word for k, word in enumerate(words)) if copied else text)
    return own


def _cites_quote(text: str, quote: str, around: list[str]) -> bool:
    """Between quotation marks, one word is enough to find the sentence it comes from."""
    said = {next(filter(None, cited), "").strip(" .,…").lower() for cited in _CITED.findall(text)}
    return any(c in quote.lower() and not any(c in t.lower() for t in around) for c in said if c)


def _naming(draft: HintDraft, brief: HintBrief) -> list[str]:
    """What the writer itself listed as giving the error away, unless the student has marked or written it."""
    marked = [m.text for m in brief.marks if _has_found_it(brief) or not m.overlapping]
    said, theirs = _roots(draft.text), _roots(" . ".join([*marked, *_own_words(brief)]))
    named = [g for g in draft.giveaways if (roots := _roots(g).rstrip("$")) and roots in said and roots not in theirs]
    return [f"anomena el que delata l'error: {', '.join(f'«{g}»' for g in named)}"] if named else []


def _roots(text: str) -> str:
    """Its words cut to the root, so that «contínua» is found in «continuïtat», each after a space, and its formulas
    without any, so that one is found at the beginning of a longer one."""
    plain = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    words = (re.sub(r"\s+", "", word) for word in _WORD.findall(plain))
    return "".join(f" {word if word.startswith('$') else word[:ROOT]}" for word in words)


def _is_hidden(brief: HintBrief) -> bool:
    """A quote as long as the rest of its part (a whole statement) is no place to keep secret."""
    part = sum(len(brief.view.fragments[number - 1]) for number in brief.view.annotatable)
    return len(brief.mistake.quote) <= part / 2


def _repeated(text: str, brief: HintBrief) -> list[str]:
    said = _WORD.findall(text.lower())
    if any(SequenceMatcher(None, said, _WORD.findall(h.text.lower())).ratio() >= SAME_HINT for h in brief.earlier):
        return ["repeteix una pista que l'alumne ja té"]
    return []


def _without_quote(brief: HintBrief) -> list[str]:
    fragments, mistake = list(brief.view.fragments), brief.mistake
    flawed = fragments.pop(mistake.fragment - 1)
    return [*fragments, flawed[: mistake.start], flawed[mistake.end :]]


def _formulas(*texts: str) -> set[str]:
    """The formulas of the texts and their pieces, without spaces, that say something: not a lone symbol or number."""
    pieces = {re.sub(r"\s+", "", piece) for text in texts if "$" in text for piece in literal_tokens(text)}
    return {piece for piece in pieces if len(_SYMBOL.findall(piece)) >= 3 and not _NOTATION.fullmatch(piece)}


def _shared_formulas(text: str, secret: list[str], known: list[str]) -> set[str]:
    """The secret formulas that the text says, between dollars or without them, and nothing known does."""

    def said(where: str, formulas: set[str]) -> set[str]:
        bare = _bare(where)
        return {f for f in formulas if f in bare and not f.isalnum()}

    kept = _formulas(*secret) - _formulas(*known)
    return (_formulas(text) & kept | said(text, kept)) - {f for k in known for f in said(k, kept)}


def _bare(text: str) -> str:
    """What is written outside the dollars, as `_formulas` would write it, in one piece."""
    prose = _FORMULA.sub(" . ", text).strip()
    return re.sub(r"\s+", "", max(literal_tokens(prose), key=len, default="")) if prose else ""


def _runs(text: str, length: int) -> set[tuple[str, ...]]:
    words = [re.sub(r"\s+", "", word) for word in _WORD.findall(text.lower())]
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def _runs_of(texts: list[str], length: int) -> set[tuple[str, ...]]:
    return {run for text in texts for run in _runs(text, length)}


def _listed(formulas: set[str]) -> str:
    return ", ".join(f"${f}$" for f in sorted(formulas))
