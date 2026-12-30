"""Over HTTP: a student with their day's allowance spent reads when they can go on, and the ready exercises still open."""

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from core.shared.domain.clock import SystemClock
from core.shared.llm.client import JsonObject, Stage
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.mistakes.builders import verified_script
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient

EVENING = 1_798_491_600.0  # 28 December 2026, 22:00 in Barcelona


@pytest.fixture
def limited(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> TestClient:
    """One generation and three answers a day, and anyone may generate."""
    monkeypatch.setenv("TUTOR_GENERATIONS_PER_DAY", "1")
    monkeypatch.setenv("TUTOR_ANSWERS_PER_DAY", "3")
    api = accept_launches(request.getfixturevalue("api"), monkeypatch)
    monkeypatch.setenv("TUTOR_GENERACIO", "tothom")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    api.app.state.tutor.config.__init__()  # re-read the environment
    return api


def _document(api: TestClient, headers: dict[str, str], new: bool = True) -> Response:
    body: JsonObject = {"exercici_id": "t2-4c", "dificultat": "facil", "nova": new}
    return api.post("/api/errades/sessions", json=body, headers=headers)


def _generate(api: TestClient, llm: ScriptedLLMClient, headers: dict[str, str]) -> Response:
    for stage, outputs in verified_script().items():
        llm.then(stage, *outputs)
    return _document(api, headers)


def test_after_the_last_generation_only_the_ready_ones_open(
    limited: TestClient, scripted_llm: ScriptedLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SystemClock, "now", lambda _self: EVENING)
    student = entered(limited, oauth_timestamp=str(int(EVENING)))
    assert _generate(limited, scripted_llm, student).json()["generada_ara"] is True

    quiz = {"font": "T2.12", "dificultat": "facil", "nova": True}
    for refused in (
        _document(limited, student),
        limited.post("/api/afirmacions/sessions", json=quiz, headers=student),
    ):
        assert refused.status_code == 429 and refused.headers["Retry-After"] == str(2 * 3600)
        assert refused.json()["detail"].startswith("Avui ja has generat 1 exercici. Demà")
    assert scripted_llm.calls(Stage.MISTAKES_GENERATION) == 1 and scripted_llm.calls(Stage.QUIZ_GENERATION) == 0

    assert _document(limited, student, new=False).json()["generada_ara"] is False
    ready_quiz = limited.post("/api/afirmacions/sessions", json=quiz | {"nova": False}, headers=student)
    assert ready_quiz.json()["generat_ara"] is False


def test_a_failed_generation_leaves_the_student_theirs(limited: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    student = entered(limited)
    assert _document(limited, student).status_code == 502  # the model answers nothing
    assert _generate(limited, scripted_llm, student).status_code == 200
    assert _document(limited, student).status_code == 429


def test_professors_and_the_professor_key_have_no_limit(limited: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    for headers in (entered(limited, roles="Instructor"), {"X-Clau-Professor": "secret"}):
        assert [_generate(limited, scripted_llm, headers).status_code for _ in range(2)] == [200, 200]


def test_a_stored_grading_is_read_again_with_the_day_spent(limited: TestClient) -> None:
    student = entered(limited)

    def post(url: str, body: JsonObject) -> Response:
        return limited.post(url, json=body, headers=student)

    whole = post("/api/errades/sessions", {"teoria_id": "T2.12"}).json()["session_id"]
    parts = post("/api/errades/sessions", {"exercici_id": "t3-3", "format": "per_parts"}).json()
    quiz = post("/api/afirmacions/sessions", {"font": "T2.12", "dificultat": "facil"}).json()["session_id"]
    part = parts["solucio"]["actual"]["part"]
    gradings: list[tuple[str, JsonObject]] = [
        (f"/api/errades/sessions/{whole}/correccio", {"anotacions": []}),
        (f"/api/errades/sessions/{parts['session_id']}/parts/{part}/correccio", {"anotacions": []}),
        (f"/api/afirmacions/sessions/{quiz}/correccio", {"respostes": []}),
    ]
    first = [post(*grading) for grading in gradings]
    assert [r.status_code for r in first] == [200, 200, 200]
    assert [post(*grading).text for grading in gradings] == [r.text for r in first]

    other = post("/api/errades/sessions", {"teoria_id": "T2.12"}).json()["session_id"]
    for _ in range(2):  # the refusal releases the session: not "being graded" the second time
        assert post(f"/api/errades/sessions/{other}/correccio", {"anotacions": []}).status_code == 429


def test_turns_and_gradings_spend_the_same_allowance(limited: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    student = entered(limited)

    def post(url: str, body: JsonObject) -> Response:
        return limited.post(url, json=body, headers=student)

    tutor = "/api/sessions/" + post("/api/sessions", {"exercici_id": "t2-4c"}).json()["session_id"]
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    assert post(f"{tutor}/missatges", {"text": "hola"}).status_code == 200
    document = post("/api/errades/sessions", {"teoria_id": "T2.12"}).json()["session_id"]
    assert post(f"/api/errades/sessions/{document}/correccio", {"anotacions": []}).status_code == 200
    quiz = post("/api/afirmacions/sessions", {"font": "T2.12", "dificultat": "facil"}).json()["session_id"]
    assert post(f"/api/afirmacions/sessions/{quiz}/correccio", {"respostes": []}).status_code == 200

    refused = post(f"{tutor}/missatges", {"text": "i ara?"})
    assert refused.status_code == 429 and "Retry-After" in refused.headers
    assert refused.json()["detail"].endswith("(3). Demà podràs continuar.")
    assert scripted_llm.calls(Stage.DIAGNOSIS) == 1


def test_a_live_hint_is_a_use_and_a_spent_day_leaves_the_stored_one(
    limited: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    student = entered(limited)
    body = {"exercici_id": "t3-3", "format": "per_parts"}
    opened = limited.post("/api/errades/sessions", json=body, headers=student).json()
    ask = f"/api/errades/sessions/{opened['session_id']}/parts/{opened['solucio']['actual']['part']}/pista"
    hints = ["Què en saps, d'això?", "Escriu-ho sencer.", "Fes-ho a poc a poc i en ordre."]
    scripted_llm.then(Stage.MISTAKES_HINT, *({"lectura": "", "delaten": ["signe"], "pista": h} for h in hints))
    assert [limited.post(ask, headers=student).json()["pistes"][-1]["pista"] for _ in hints] == hints

    another = limited.post("/api/errades/sessions", json=body, headers=student).json()["session_id"]
    ask = ask.replace(opened["session_id"], another)
    stored = limited.post(ask, headers=student)
    assert stored.status_code == 200 and stored.json()["pistes"][-1]["pista"] not in hints
    assert limited.post(ask, headers=student).status_code == 429
    assert scripted_llm.calls(Stage.MISTAKES_HINT) == 3
