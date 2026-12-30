"""What a professor who enters from the platform may see: the work of their activity, and nothing of another one."""

import pytest
from fastapi.testclient import TestClient

from core.shared.llm.client import Stage
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient

ADMIN = {"X-Clau-Professor": "secret"}
OTHER = "another activity"


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Demo mode off: it would make everyone whoever runs the tool."""
    monkeypatch.delenv("TUTOR_DEMO")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    return accept_launches(api, monkeypatch)


def _conversation(api: TestClient, llm: ScriptedLLMClient, headers: dict[str, str]) -> str:
    sid = api.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=headers).json()["session_id"]
    llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"}).then(Stage.GUARD, OK)
    assert api.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=headers).status_code == 200
    return sid


def test_a_professor_reviews_their_activity_and_nothing_else(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    here = _conversation(lti, scripted_llm, entered(lti))
    elsewhere = _conversation(lti, scripted_llm, entered(lti, resource_link_id=OTHER))
    anonymous = _conversation(lti, scripted_llm, {})

    professor = entered(lti, user_id="prof", roles="Instructor")
    [row] = lti.get("/api/professor/sessions", headers=professor).json()
    assert row["id"] == here and row["alumne"]
    assert lti.get(f"/api/professor/sessions/{here}", headers=professor).json()[0]["alumne"] == "hola"
    for hidden in (elsewhere, anonymous):
        assert lti.get(f"/api/professor/sessions/{hidden}", headers=professor).status_code == 404
    assert len(lti.get("/api/professor/sessions", headers=ADMIN).json()) == 3


def test_a_student_reviews_nobody(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    sid = _conversation(lti, scripted_llm, entered(lti))
    for headers in (entered(lti), entered(lti, user_id="9999"), {}):
        assert lti.get("/api/professor/sessions", headers=headers).status_code == 403
        assert lti.get(f"/api/professor/sessions/{sid}", headers=headers).status_code == 403


def test_the_list_names_nobody(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    """A label that tells two students apart, and nothing the platform knows them by."""
    users = ("platform-user-1", "platform-user-2")  # no random code of the answer can contain them
    for user in users:
        _conversation(lti, scripted_llm, entered(lti, user_id=user))
    rows = lti.get("/api/professor/sessions", headers=entered(lti, user_id="prof", roles="Instructor")).json()
    assert len({r["alumne"] for r in rows}) == 2
    assert not any(user in str(rows) for user in users)


def test_a_professor_sees_the_solutions_and_the_traces_of_their_own_practice(
    lti: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    body = {"exercici_id": "t2-4c"}
    assert "passos" not in lti.post("/api/sessions", json=body, headers=entered(lti)).json()
    professor = entered(lti, roles="Instructor")
    assert lti.post("/api/sessions", json=body, headers=professor).json()["passos"]
    assert lti.get("/api/config", headers=professor).json()["panell_professor"] is True


def test_only_whoever_runs_the_tool_starts_a_paid_generation_or_sees_the_model_setup(lti: TestClient) -> None:
    config = lti.get("/api/config", headers=entered(lti, roles="Instructor")).json()
    assert config["pot_generar"] is False and config["provider"] is None
    config = lti.get("/api/config", headers=ADMIN).json()
    assert config["pot_generar"] is True and config["provider"] == "openai"


def test_the_key_of_whoever_runs_the_tool_wins_over_an_activity(
    lti: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    _conversation(lti, scripted_llm, entered(lti, resource_link_id=OTHER))
    assert len(lti.get("/api/professor/sessions", headers=entered(lti) | ADMIN).json()) == 1


def test_every_professor_route_is_closed_to_students_and_strangers(lti: TestClient) -> None:
    routes = [
        (method, path.format(session_id="0" * 32, report_id="0" * 32))
        for path, methods in lti.app.openapi()["paths"].items()
        if path.startswith("/api/professor/")
        for method in methods
    ]
    assert len(routes) >= 7
    for method, path in routes:
        for headers in ({}, entered(lti), {"X-Clau-Professor": "wrong"}):
            assert lti.request(method, path, headers=headers).status_code in (401, 403), (method, path, headers)
