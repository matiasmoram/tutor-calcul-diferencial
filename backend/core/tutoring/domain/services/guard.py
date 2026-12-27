"""Deterministic checks of a draft reply before it reaches the student (the LLM judge comes after them).

The problems are Catalan: they are fed back to the writer as the reason a draft was rejected."""

import logging
import re
from collections.abc import Mapping, Sequence

from core.course.domain.entities.theory_item import TheoryItem
from core.course.domain.services.citations import CITATION, CitationKey, citation_key, citation_keys
from core.shared.math.latex_cas import explain, literal_tokens
from core.shared.math.latex_vocabulary import unknown_commands
from core.tutoring.domain.services.turn_reading import MAX_HINT_LEVEL
from core.tutoring.domain.values.guard_verdict import GuardVerdict, Violation
from core.tutoring.domain.values.plan import Action, Plan

_log = logging.getLogger(__name__)
_DISPLAY = re.compile(r"\$\$.*?\$\$", re.DOTALL)
_MATH = re.compile(r"\$[^$]*\$")
_NOT_ENDS = re.compile(r"\b(p\. ?ex|etc|vs|cf|pàg|núm)\.|^\s*\d+\.\s", re.IGNORECASE | re.MULTILINE)
_SENTENCE_END = re.compile(r"[.!?…]+(\s|$)")
# The faults that are only a matter of degree, by action: a little too much help, or not quite what was asked. An action
# that closes, shows or withholds something is missing here: not following it is not a matter of degree.
_HELPS: frozenset[Violation] = frozenset({"excedeix_nivell_pista", "no_segueix_l_accio", "no_respon_a_l_alumne"})
_QUESTIONS: frozenset[Violation] = frozenset({"excedeix_nivell_pista"})
_TOLERATED: Mapping[Action, frozenset[Violation]] = {
    "pista": _HELPS,
    "validar_i_avancar": _HELPS,
    "explicar_concepte": _HELPS,
    "questionar_error": _QUESTIONS,
    "questionar_resultat": _QUESTIONS,
    "demanar_justificacio": _QUESTIONS,
}
CAS_ERROR_PROBLEM = "comprovació CAS: error intern"


def tolerable(plan: Plan, verdict: GuardVerdict, reached: int = 0) -> bool:
    """A rejected reply that still helps more than the authored message. A plan with its own question from the sheet has
    a better one. `reached`: the hint level already given on the step."""
    faults = set(verdict.violations)
    # At the top level only the judge keeps the whole step back: too much help there may be all of it.
    if "excedeix_nivell_pista" in faults and max(plan.hint_level, reached) >= MAX_HINT_LEVEL:
        return False
    return bool(faults) and not plan.suggested_question and faults <= _TOLERATED.get(plan.action, frozenset())


def _compact(text: str) -> str:
    return re.sub(r"\s+|\\[,;!: ]|\\left|\\right", "", text).replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")


def _literal_sides(texts: Sequence[str]) -> set[str]:
    """The whole formula pieces of the permitted texts, compacted. A draft side is only whitelisted by spelling when
    it is one of them, never a substring of one: "x-2y" must not pass because "x-2y-z" is permitted."""
    return {_compact(token) for text in texts for token in literal_tokens(text)}


def count_sentences(text: str) -> int:
    prose = _NOT_ENDS.sub("X", _MATH.sub("X", _DISPLAY.sub("X", text))).strip()
    return max(1, len(_SENTENCE_END.findall(prose))) if prose else 0


def deterministic_check(message: str, plan: Plan, permitted: Sequence[str] = ()) -> list[str]:
    """`permitted`: texts the reply may draw formulas from (allowed content, statement, theory, student's words)."""
    problems: list[str] = []
    if not message.strip():
        return ["missatge buit"]
    for pattern in plan.forbidden_patterns:
        m = re.search(pattern, message, flags=re.IGNORECASE | re.MULTILINE)
        if m:
            problems.append(f"conté contingut prohibit: «{m.group(0)}» (patró {pattern})")
    # Formulas equivalent to forbidden content, whatever the notation ("\\frac14" vs "0.25"): regexes only see spelling.
    if plan.forbidden_texts:
        try:
            hits = explain(message, plan.forbidden_texts, list(permitted))
        except Exception as e:
            # Fail closed, like a timeout: a draft the CAS could not verify never reaches the student.
            hits = []
            _log.warning("CAS check failed: %s", type(e).__name__)
            problems.append(CAS_ERROR_PROBLEM)
        literal = _literal_sides(permitted) if hits else set()
        for side, forbidden in hits:
            # A formula copied literally from allowed text (e.g. an integrand sympy cannot read) is never a leak.
            if _compact(side) not in literal:
                problems.append(f"fórmula que revela contingut no permès: «{side}» (equival a «{forbidden}»)")
    unknown = unknown_commands(message)
    if unknown:
        names = ", ".join(f"\\{c}" for c in sorted(unknown))
        problems.append(f"ordres LaTeX que no existeixen (KaTeX les mostraria com a error): {names}")
    if plan.requires_question and "?" not in message:
        problems.append("el pla requereix acabar amb una pregunta i no n'hi ha cap")
    n = count_sentences(message)
    if n > plan.max_sentences + 1:
        problems.append(f"massa llarg: {n} frases (màxim {plan.max_sentences})")
    return problems


def citation_problems(
    message: str, theory: Sequence[TheoryItem], topic: int | None, permitted: Sequence[str] = ()
) -> list[str]:
    """Citations of theory items outside the allowed set (a reserved item can name the whole strategy).

    A citation is fine when it names an allowed item or when a permitted text (allowed content, statement) cites
    the same item. A citation without a topic refers to `topic`, as the web's linker reads it."""

    def keys(text: str) -> list[tuple[CitationKey, str]]:
        return [(citation_key(m, topic), m.group(0)) for m in CITATION.finditer(text)]

    allowed = set(citation_keys(theory))
    allowed |= {key for text in permitted for key, _ in keys(text)}
    bad = list(dict.fromkeys(cited for key, cited in keys(message) if key not in allowed))
    return [f"cita teoria que no és a la llista permesa: «{c}»" for c in bad]
