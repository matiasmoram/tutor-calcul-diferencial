"""The JSON contracts with the model: closed enums, Catalan keys, normalization of what comes back."""

import pytest

from core.tutoring.domain.services.theory_access import concept_question_ids
from core.tutoring.domain.values.guard_verdict import VIOLATIONS, GuardVerdict
from core.tutoring.domain.values.plan import Action, Plan
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.infra.llm_schemas import DIAGNOSIS_KEYS, diagnosis_schema, guard_schema
from core.tutoring.infra.prompts import plan_text
from tests.core.tutoring.builders import COURSE, EX4C, diagnosis, diagnosis_json


def test_diagnosis_schema_uses_closed_enums() -> None:
    schema = diagnosis_schema(EX4C)
    props = schema["properties"]
    assert isinstance(props, dict)
    assert props["pas_actual"]["enum"] == [*EX4C.step_ids, "cap"]
    assert "altre" in props["errors_detectats"]["items"]["enum"]
    assert schema["required"] == DIAGNOSIS_KEYS == list(props)
    assert DIAGNOSIS_KEYS[0] == "evidencia" and DIAGNOSIS_KEYS[-1] == "teoria_pregunta"
    # The model writes in this order: a step decided before looking for its mistakes is credited with them.
    assert DIAGNOSIS_KEYS.index("error_altre") < DIAGNOSIS_KEYS.index("estat_passos")


def test_only_a_closing_lets_the_guard_refute_the_diagnosis() -> None:
    def violations(action: Action) -> list[str]:
        props = guard_schema(Plan(action=action, reason="", target_step=None, hint_level=0))["properties"]
        assert isinstance(props, dict) and props["veredicte"]["enum"] == ["ok", "rebutjat"]
        return props["infraccions"]["items"]["enum"]

    assert violations("tancar") == list(VIOLATIONS)
    assert set(VIOLATIONS) - set(violations("pista")) == {"diagnostic_equivocat"}


def test_diagnosis_concept_ids_exclude_reserved_items() -> None:
    some = EX4C.all_refs()[0]
    ex = EX4C.model_copy(update={"reserved_theory": [some]})
    assert some.item_id in concept_question_ids(COURSE, EX4C)
    assert some.item_id not in concept_question_ids(COURSE, ex)


def test_normalization_completes_the_steps_and_drops_unusable_ids() -> None:
    raw = diagnosis(
        estat_passos=[{"pas": "acotar", "estat": "en_curs"}, {"pas": "inventat", "estat": "completat"}],
        errors_detectats=["altre", "camins_com_a_prova", "camins_com_a_prova"],
        teoria_pregunta=["T2.6", "T9.1", "T2.6", "T2.7", "T2.8"],
    )
    d = raw.normalized(EX4C.step_ids, ["T2.6", "T2.7", "T2.8"])
    assert [(s.step_id, s.state) for s in d.step_states] == [
        (s, "en_curs" if s == "acotar" else "no_iniciat") for s in EX4C.step_ids
    ]
    assert d.detected_mistakes == ["camins_com_a_prova"]  # "altre" without a description is dropped
    assert d.question_theory == ["T2.6", "T2.7"]


def test_values_serialize_to_the_catalan_contract() -> None:
    d = diagnosis()
    assert d.model_dump() == diagnosis_json() | {"teoria_pregunta": []}
    state = SessionState(completed=["candidat"], turns=2, closed=True)
    dumped = state.model_dump()
    assert dumped["completats"] == ["candidat"] and dumped["torns"] == 2 and dumped["tancat"]
    assert SessionState.model_validate(dumped) == state


def test_inconsistent_guard_verdicts_fail_closed() -> None:
    v = GuardVerdict.model_validate({"veredicte": "ok", "infraccions": ["revela_resultat"], "explicacio": ""})
    assert not v.consistent().approved
    v = GuardVerdict.model_validate({"veredicte": "rebutjat", "infraccions": [], "explicacio": ""})
    assert not v.consistent().approved and v.consistent().violations == []


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"may_state_result": True}, "sí"),
        ({"result_stated_by_student": True}, "l'alumne l'ha dit i és correcte"),
        ({"action": "questionar_resultat"}, "NO: digues que el que proposa no és correcte"),
        ({}, "NO (ni confirmar ni desmentir"),
    ],
)
def test_the_writer_is_told_what_it_may_say_about_the_result(changes: dict[str, object], expected: str) -> None:
    plan = Plan.model_validate(
        {"action": "demanar_raonament", "reason": "", "target_step": None, "hint_level": 0} | changes
    )
    [line] = [
        line for line in plan_text(plan, "").splitlines() if "resultat final" in line.lower() and expected in line
    ]
    assert line.split(": ", 1)[1].startswith(expected)
