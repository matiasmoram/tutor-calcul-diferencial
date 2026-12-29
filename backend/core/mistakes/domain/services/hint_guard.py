"""What code can check of a hint before the student reads it: that it can be read, that it does not give the answer and
that it is not one they already have. Problems are Catalan: they go back to the writer as the reasons of a rejection."""

import re
import unicodedata
from difflib import SequenceMatcher

from core.mistakes.domain.services.generation_checks import INTERNAL_CODE, INTERNAL_CODE_MESSAGE, unknown_message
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
_CITED = re.compile(r"«([^»]+)»")
_PARAGRAPHS = re.compile(r"par[àa]grafs?\s+(\d+(?:\s*(?:,|i|o)\s*\d+)*)", re.IGNORECASE)
_VERDICT = re.compile(
    r"\bl['’]error (?:és|està|es troba|rau|consisteix)\b"
    r"|\b(?:hauria|caldria|cal|ha) (?:de )?(?:dir|posar|escriure)(?:-hi|-se)?:? [«$]"
    r"|\b(?:has (?:encertat|trobat|marcat bé)|aquí (?:no )?hi ha l['’]?(?:cap )?error)\b"
    r"|\b(?:aquest|el) (?:lloc|tros) (?:no )?és (?:el )?(?:correcte|bo|encertat|erroni)\b",
    re.IGNORECASE,
)


def hint_problems(draft: HintDraft, brief: HintBrief) -> list[str]:
    """Empty when the hint can be shown."""
    text = draft.text
    if not text.strip():
        return ["la pista és buida"]
    return [*_unreadable(text), *_giving_away(text, brief), *_naming(draft, brief), *_repeated(text, brief)]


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
    """The error's place, unless the student has marked it, and its reason, unless they have written it."""
    problems: list[str] = []
    mistake = brief.mistake
    known = [*brief.view.fragments, *brief.student_words]
    answer = [mistake.explanation, mistake.correction]
    if m := _VERDICT.search(text):
        problems.append(f"diu on és l'error o si l'alumne l'ha encertat («{m.group()}»)")
    if formulas := _formulas(text) & _formulas(*answer) - _formulas(*known):
        problems.append(f"dona fórmules o dades de l'explicació de l'error: {_listed(formulas)}")
    if _runs(text, COPIED_WORDS) & _runs_of(answer, COPIED_WORDS) - _runs_of(known, COPIED_WORDS):
        problems.append("copia l'explicació o la correcció de l'error")
    if any(m.overlapping for m in brief.marks) or not _is_hidden(brief):
        return problems
    around = [*_without_quote(brief), *brief.student_words]
    if formulas := _formulas(text) & _formulas(mistake.quote) - _formulas(*around):
        problems.append(f"assenyala el lloc de l'error amb una fórmula que només surt allà: {_listed(formulas)}")
    copied = _runs(text, COPIED_WORDS_OF_QUOTE) & _runs(mistake.quote, COPIED_WORDS_OF_QUOTE)
    if copied - _runs_of(around, COPIED_WORDS_OF_QUOTE) or _cites_quote(text, mistake.quote, around):
        problems.append("cita la frase de l'error, que l'alumne no ha marcat")
    if len(brief.view.annotatable) > 1 and _paragraphs(text) - {m.fragment for m in brief.marks}:
        problems.append("envia l'alumne a un paràgraf que no ha marcat")
    return problems


def _cites_quote(text: str, quote: str, around: list[str]) -> bool:
    """Between «», one word is enough to find the sentence it comes from."""
    said = {cited.strip(" .,…").lower() for cited in _CITED.findall(text)}
    return any(c in quote.lower() and not any(c in t.lower() for t in around) for c in said if c)


def _naming(draft: HintDraft, brief: HintBrief) -> list[str]:
    """What the writer itself listed as giving the error away, unless the student has marked or written it."""
    said, theirs = _roots(draft.text), _roots(" . ".join([*(m.text for m in brief.marks), *brief.student_words]))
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


def _runs(text: str, length: int) -> set[tuple[str, ...]]:
    words = [re.sub(r"\s+", "", word) for word in _WORD.findall(text.lower())]
    return {tuple(words[i : i + length]) for i in range(len(words) - length + 1)}


def _runs_of(texts: list[str], length: int) -> set[tuple[str, ...]]:
    return {run for text in texts for run in _runs(text, length)}


def _paragraphs(text: str) -> set[int]:
    return {int(number) for m in _PARAGRAPHS.finditer(text) for number in re.findall(r"\d+", m.group(1))}


def _listed(formulas: set[str]) -> str:
    return ", ".join(f"${f}$" for f in sorted(formulas))
