"""GET /api/professor/estadistiques: how a group is doing, for the professor of its activity."""

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api.schemas.statistics import TutorStatisticsResponse
from core.shared.llm.client import JsonObject, Stage
from core.tutoring.domain.services.statistics import tutor_statistics
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.tutor_practice import TutorPractice
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.tutoring.builders import EX4C, OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient
from tests.fixtures.course import authored_course

URL = "/api/professor/estadistiques"
ADMIN = {"X-Clau-Professor": "secret"}
OTHER = "another activity"


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("TUTOR_DEMO")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    return accept_launches(api, monkeypatch)


def _professor(api: TestClient, **changes: str) -> dict[str, str]:
    return entered(api, **({"user_id": "prof", "roles": "Instructor"} | changes))


def _practise(api: TestClient, llm: ScriptedLLMClient, headers: dict[str, str]) -> None:
    """One message to the tutor, one empty document and one empty quiz handed in."""
    sid = api.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=headers).json()["session_id"]
    llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"}).then(Stage.GUARD, OK)
    assert api.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=headers).status_code == 200
    for mode, start, submission in (
        ("errades", {"exercici_id": "t2-4c"}, {"anotacions": []}),
        ("afirmacions", {"font": "T2.12", "dificultat": "facil"}, {"respostes": []}),
    ):
        sid = api.post(f"/api/{mode}/sessions", json=start, headers=headers).json()["session_id"]
        out = api.post(f"/api/{mode}/sessions/{sid}/correccio", json=submission, headers=headers)
        assert out.status_code == 200


def _statistics(api: TestClient, headers: dict[str, str], **params: str) -> JsonObject:
    out = api.get(URL, headers=headers, params=params)
    assert out.status_code == 200, out.text
    return out.json()


def test_the_three_modes_are_taken_together(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    for user in ("4821", "9999"):
        _practise(lti, scripted_llm, entered(lti, user_id=user))
    found = _statistics(lti, _professor(lti))
    assert (found["us"]["alumnes"], found["us"]["sessions"], found["us"]["anonimes"]) == (2, 6, 0)
    assert sum(w["sessions"] for w in found["us"]["setmanes"]) == 6
    [exercise] = found["tutor"]["exercicis"]
    assert exercise["exercici"] == {"id": "t2-4c", "etiqueta": "Tema 2, 4(c)", "llista": "tema-2"}
    assert (exercise["sessions"], exercise["alumnes"], exercise["missatges"]) == (2, 2, 1.0)
    assert (found["errades"]["lliurades"], found["errades"]["nota"], found["errades"]["trobats"]) == (2, 0, 0)
    assert found["afirmacions"]["fonts"][0]["font"]["etiqueta"] == "Proposició 12 (Tema 2)"
    assert all(a["enunciat"] and a["fallades"] == 2 for a in found["afirmacions"]["afirmacions"])


def test_a_hard_step_and_a_misconception_are_named_as_the_course_names_them() -> None:
    course = authored_course()
    mistake = next(m for m in EX4C.common_mistakes if m.misconception)
    misconception = course.misconceptions[mistake.misconception or ""]
    state = SessionState(turns=1, shown=[EX4C.steps[1].id], mistakes_seen={mistake.id: 1})
    practice = TutorPractice(exercise_id=EX4C.id, participant_id=None, opened_at=1.0, state=state)
    found = TutorStatisticsResponse.from_entity(tutor_statistics([practice], course), course)
    hard = found.exercicis[0].pas_dificil
    assert hard and (hard.titol, hard.sessions) == (EX4C.steps[1].title, 1)
    [named] = found.concepcions
    assert (named.nom, named.descripcio) == (misconception.name, misconception.description)


def test_a_professor_sees_their_activity_and_whoever_runs_the_tool_every_one(
    lti: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    for headers in (entered(lti), entered(lti, resource_link_id=OTHER), {}):
        _practise(lti, scripted_llm, headers)
    assert _statistics(lti, _professor(lti))["us"]["sessions"] == 3
    everyone = _statistics(lti, ADMIN)["us"]
    assert (everyone["sessions"], everyone["anonimes"]) == (9, 3)


def test_a_student_sees_no_statistics(lti: TestClient) -> None:
    for headers in (entered(lti), {}):
        assert lti.get(URL, headers=headers).status_code == 403


def test_they_name_nobody(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    """Not even the code this tool gives each student."""
    _practise(lti, scripted_llm, entered(lti, user_id="platform-user-77"))
    professor = _professor(lti)
    [row] = lti.get("/api/professor/sessions", headers=professor).json()
    text = lti.get(URL, headers=professor).text
    assert "platform-user-77" not in text and row["alumne"] not in text


def test_a_group_that_has_not_started_has_empty_statistics(lti: TestClient) -> None:
    found = _statistics(lti, _professor(lti))
    assert found["us"] == {"alumnes": 0, "sessions": 0, "anonimes": 0, "setmanes": []}
    assert found["errades"]["nota"] is None and found["afirmacions"]["nota"] is None


def test_a_period_leaves_the_rest_out(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    _practise(lti, scripted_llm, entered(lti))
    professor = _professor(lti)
    assert _statistics(lti, professor, des_de="2020-01-01T00:00:00Z")["us"]["sessions"] == 3
    assert _statistics(lti, professor, des_de="2999-01-01T00:00:00Z")["us"]["sessions"] == 0
    for wrong in ({"des_de": "ahir"}, {"des_de": "2026-12-02T00:00:00Z", "fins": "2026-12-01T00:00:00Z"}):
        assert lti.get(URL, headers=professor, params=wrong).status_code == 422
