"""Which rejected drafts may still be sent, by action (`guard.tolerable`)."""

from typing import get_args

import pytest

from core.tutoring.domain.services.guard import tolerable
from core.tutoring.domain.values.guard_verdict import VIOLATIONS, GuardVerdict, Violation
from core.tutoring.domain.values.plan import Action, Plan

TOO_MUCH: Violation = "excedeix_nivell_pista"
OFF_ACTION: Violation = "no_segueix_l_accio"
OFF_QUESTION: Violation = "no_respon_a_l_alumne"
HELPS = {TOO_MUCH, OFF_ACTION, OFF_QUESTION}
EXPECTED: dict[Action, set[Violation]] = {
    "pista": HELPS,
    "validar_i_avancar": HELPS,
    "explicar_concepte": HELPS,
    "questionar_error": {TOO_MUCH},
    "questionar_resultat": {TOO_MUCH},
    "demanar_justificacio": {TOO_MUCH},
}


def _plan(action: Action, question: str | None = None) -> Plan:
    return Plan(action=action, reason="", target_step=None, hint_level=1, suggested_question=question)


def _rejected(*violations: Violation) -> GuardVerdict:
    return GuardVerdict(verdict="rebutjat", violations=list(violations), explanation="")


@pytest.mark.parametrize("action", get_args(Action))
def test_only_faults_of_degree_of_the_action(action: Action) -> None:
    """An action that closes, shows a step or withholds the verdict on a guess has none."""
    allowed = {v for v in VIOLATIONS if tolerable(_plan(action), _rejected(v))}
    assert allowed == EXPECTED.get(action, set())
    assert not tolerable(_plan(action), _rejected())


def test_a_serious_fault_beside_one_of_degree() -> None:
    assert tolerable(_plan("pista"), _rejected(TOO_MUCH, OFF_ACTION))
    assert not tolerable(_plan("pista"), _rejected(TOO_MUCH, "revela_pas_futur"))


def test_too_much_help_at_the_top_level_may_be_the_whole_step() -> None:
    top = _plan("pista").model_copy(update={"hint_level": 3})
    assert not tolerable(top, _rejected(TOO_MUCH)) and tolerable(top, _rejected(OFF_QUESTION))
    assert not tolerable(_plan("explicar_concepte"), _rejected(TOO_MUCH), reached=3)


def test_the_question_of_the_sheet_is_better_than_a_rejected_draft() -> None:
    assert not tolerable(_plan("questionar_error", "Per quins camins ho has provat?"), _rejected(TOO_MUCH))
