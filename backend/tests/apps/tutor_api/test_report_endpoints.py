"""Flags ("avisos"): anyone flags what looks wrong; professors read their activity's; whoever runs the tool reads
every one, and the model calls of a session."""

import pytest
from fastapi.testclient import TestClient

from core.shared.llm.client import Stage
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient

ADMIN = {"X-Clau-Professor": "secret"}


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("TUTOR_DEMO")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    return accept_launches(api, monkeypatch)


def _flag(api: TestClient, headers: dict[str, str], comment: str = "La pista diu que el límit val 1 i val 0.") -> str:
    body = {"mode": "tutor", "sessio": "a" * 32, "on": "torn 2", "mostrat": "El límit val 1.", "comentari": comment}
    r = api.post("/api/avisos", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_a_student_flags_and_their_professor_reads_and_resolves_it(lti: TestClient) -> None:
    student = entered(lti, user_id="alu", roles="Learner")
    report_id = _flag(lti, student)
    professor = entered(lti, user_id="prof", roles="Instructor")
    [report] = lti.get("/api/professor/avisos", headers=professor).json()
    assert report["id"] == report_id and report["rol"] == "alumne" and report["estat"] == "obert"
    assert report["mostrat"] == "El límit val 1." and report["on"] == "torn 2" and report["alumne"]
    done = lti.post(
        f"/api/professor/avisos/{report_id}/estat", json={"estat": "resolt", "nota": "Corregit."}, headers=professor
    )
    assert done.status_code == 200 and done.json()["estat"] == "resolt" and done.json()["resolt"]
    assert lti.get("/api/professor/avisos", params={"estat": "obert"}, headers=professor).json() == []


def test_a_professor_sees_only_their_activitys_flags_and_the_operator_sees_all(lti: TestClient) -> None:
    _flag(lti, entered(lti, user_id="alu", roles="Learner", resource_link_id="activitat-a"))
    _flag(lti, entered(lti, user_id="alu2", roles="Learner", resource_link_id="activitat-b"))
    other = entered(lti, user_id="prof", roles="Instructor", resource_link_id="activitat-b")
    reports = lti.get("/api/professor/avisos", headers=other).json()
    assert len(reports) == 1
    assert len(lti.get("/api/professor/avisos", headers=ADMIN).json()) == 2
    foreign = next(r for r in lti.get("/api/professor/avisos", headers=ADMIN).json() if r["id"] != reports[0]["id"])
    r = lti.post(f"/api/professor/avisos/{foreign['id']}/estat", json={"estat": "resolt"}, headers=other)
    assert r.status_code == 404


def test_a_student_cannot_read_flags(lti: TestClient) -> None:
    student = entered(lti, user_id="alu", roles="Learner")
    _flag(lti, student)
    assert lti.get("/api/professor/avisos", headers=student).status_code == 403


@pytest.mark.parametrize("comment", ["", "   "])
def test_a_flag_needs_a_reason(lti: TestClient, comment: str) -> None:
    student = entered(lti, user_id="alu", roles="Learner")
    body = {"mode": "tutor", "comentari": comment}
    assert lti.post("/api/avisos", json=body, headers=student).status_code == 422


@pytest.mark.parametrize("field", ["comentari", "mostrat", "on", "pagina", "sessio"])
def test_a_control_character_in_a_flag_is_a_422_not_a_500(lti: TestClient, field: str) -> None:
    student = entered(lti, user_id="alu", roles="Learner")
    body = {"mode": "tutor", "comentari": "Està malament."} | {field: "a\x00b"}
    assert lti.post("/api/avisos", json=body, headers=student).status_code == 422


def test_a_control_character_in_a_resolution_note_is_a_422(lti: TestClient) -> None:
    report_id = _flag(lti, entered(lti, user_id="alu", roles="Learner"))
    body = {"estat": "resolt", "nota": "a\x00b"}
    assert lti.post(f"/api/professor/avisos/{report_id}/estat", json=body, headers=ADMIN).status_code == 422


def test_whoever_flags_is_recorded_with_their_role(lti: TestClient) -> None:
    _flag(lti, entered(lti, user_id="alu", roles="Learner"))
    _flag(lti, entered(lti, user_id="prof", roles="Instructor"))
    _flag(lti, ADMIN)
    assert sorted(r["rol"] for r in lti.get("/api/professor/avisos", headers=ADMIN).json()) == [
        "alumne",
        "operador",
        "professor",
    ]


def test_the_operator_reads_a_sessions_model_calls(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    student = entered(lti, user_id="alu", roles="Learner")
    sid = lti.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=student).json()["session_id"]
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    assert lti.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=student).status_code == 200
    calls = lti.get(f"/api/professor/crides/{sid}", headers=ADMIN).json()
    assert {c["etapa"] for c in calls} >= {"diagnosis", "reply"} and all(c["ok"] for c in calls)
    professor = entered(lti, user_id="prof", roles="Instructor")
    assert lti.get(f"/api/professor/crides/{sid}", headers=professor).status_code == 403
