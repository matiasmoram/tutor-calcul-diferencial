"""The setting that says which assistant holds which prompt."""

import pytest

from core.shared.llm.infra.lamb.assistants import Assistants, fingerprint

STORED = "Ets el mòdul de diagnosi."
ASSISTANTS = Assistants(general=10, by_name={"tutor_diagnosis": (11, fingerprint(STORED))})


def test_an_assistant_is_found_by_the_exact_prompt_it_holds() -> None:
    assert ASSISTANTS.holding(STORED) == 11
    assert ASSISTANTS.holding(STORED + " ") is None


def test_the_assistants_survive_a_round_trip() -> None:
    assert Assistants.parse(str(ASSISTANTS)) == ASSISTANTS


@pytest.mark.parametrize("text", ["", "diagnosis=1@abc", "general=x", "general=1,diagnosis=2", "general=1,x=2@zz"])
def test_unreadable_assistants_are_refused(text: str) -> None:
    with pytest.raises(ValueError, match="LAMB_ASSISTANTS"):
        Assistants.parse(text)
