"""GET /api/professor/exportacio/{tutor,errades,afirmacions}: the whole record of a scope, without names."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api.rate_limiter import RateLimiter
from core.shared.llm.client import JsonObject, Stage
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient

ADMIN = {"X-Clau-Professor": "secret"}
MODES = ["tutor", "errades", "afirmacions"]
STARTS: dict[str, tuple[str, JsonObject]] = {
    "tutor": ("/api/sessions", {"exercici_id": "t2-4c"}),
    "errades": ("/api/errades/sessions", {"exercici_id": "t2-4c"}),
    "afirmacions": ("/api/afirmacions/sessions", {"font": "T2.12", "dificultat": "facil"}),
}


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("TUTOR_DEMO")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    return accept_launches(api, monkeypatch)


def _start(api: TestClient, mode: str, headers: dict[str, str]) -> str:
    url, body = STARTS[mode]
    return api.post(url, json=body, headers=headers).json()["session_id"]


def _professor(api: TestClient) -> dict[str, str]:
    return entered(api, user_id="prof", roles="Instructor")


def _export(api: TestClient, mode: str, headers: dict[str, str], **params: object) -> JsonObject:
    out = api.get(f"/api/professor/exportacio/{mode}", headers=headers, params=params)  # type: ignore[arg-type]
    assert out.status_code == 200, out.text
    return out.json()


def _keys(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value).union(*(_keys(v) for v in value.values()))
    return set().union(*(_keys(v) for v in value)) if isinstance(value, list) else set()


def test_a_tutor_conversation_is_exported_with_what_the_tutor_saw_in_it(
    lti: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    student = entered(lti)
    sid = _start(lti, "tutor", student)
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json(errors_detectats=["camins_com_a_prova"]))
    scripted_llm.then(Stage.REPLY, {"text": "Què has provat?"}).then(Stage.GUARD, OK)
    lti.post(f"/api/sessions/{sid}/missatges", json={"text": "per rectes dona 0"}, headers=student)

    [session] = _export(lti, "tutor", _professor(lti))["sessions"]
    assert (session["mode"], session["sessio"], session["exercici"]) == ("tutor", sid, "t2-4c")
    assert session["alumne"] and session["activitat"] and session["resolt"] is False
    [turn] = session["torns"]
    assert (turn["alumne"], turn["tutor"], turn["num"]) == ("per rectes dona 0", "Què has provat?", 1)
    assert turn["errors"] == ["camins_com_a_prova"] and turn["intencio"] == "mostra_treball"
    assert turn["tokens"] == 36 and turn["models"] == ["scripted"]  # three calls of 12


def test_the_export_holds_no_solution(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    """Nothing a student must not read leaves with their work: no released content, no drafts, no prompts."""
    student = entered(lti)
    sid = _start(lti, "tutor", student)
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    lti.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=student)
    [session] = _export(lti, "tutor", _professor(lti))["sessions"]
    assert not {"trace", "contingut_permes", "textos_prohibits", "regex_prohibides"} & set(session["torns"][0])


@pytest.mark.parametrize(
    ("mode", "submission", "solutions"),
    [
        ("errades", {"anotacions": []}, {"errors", "correccio", "explicacio_error", "resolucio", "fragments"}),
        ("afirmacions", {"respostes": []}, {"solucio", "resolucio", "contraexemple", "idees_clau", "comprovacions"}),
    ],
)
def test_the_export_of_a_graded_mode_holds_no_solution(
    lti: TestClient, mode: str, submission: JsonObject, solutions: set[str]
) -> None:
    student = entered(lti)
    sid = _start(lti, mode, student)
    lti.post(f"/api/{mode}/sessions/{sid}/correccio", json=submission, headers=student)
    [session] = _export(lti, mode, _professor(lti))["sessions"]
    assert session.get("lliuraments") or session.get("lliurament")
    assert not solutions & _keys(session)


def test_a_graded_document_is_exported_with_the_students_annotations(lti: TestClient) -> None:
    student = entered(lti)
    sid = _start(lti, "errades", student)
    lti.post(f"/api/errades/sessions/{sid}/correccio", json={"anotacions": []}, headers=student)
    [session] = _export(lti, "errades", _professor(lti))["sessions"]
    assert (session["sessio"], session["font_id"], session["format"]) == (sid, "t2-4c", "sencer")
    [submission] = session["lliuraments"]
    assert submission["part"] is None and submission["nota"] == 0 and submission["anotacions"] == []


def test_a_quiz_is_exported_with_its_answers(lti: TestClient) -> None:
    student = entered(lti)
    sid = _start(lti, "afirmacions", student)
    lti.post(f"/api/afirmacions/sessions/{sid}/pista/a1", headers=student)
    lti.post(f"/api/afirmacions/sessions/{sid}/correccio", json={"respostes": []}, headers=student)
    [session] = _export(lti, "afirmacions", _professor(lti))["sessions"]
    assert session["sessio"] == sid and session["pistes"] == ["a1"]
    assert session["lliurament"]["nota"] == 0 and len(session["lliurament"]["respostes"]) == 6
    assert {"id", "resposta", "justificacio", "encert", "avaluacio", "punts"} <= set(
        session["lliurament"]["respostes"][0]
    )


@pytest.mark.parametrize("mode", MODES)
def test_a_professor_exports_their_activity_and_nothing_else(lti: TestClient, mode: str) -> None:
    mine = _start(lti, mode, entered(lti))
    others = {_start(lti, mode, entered(lti, resource_link_id="another activity")), _start(lti, mode, {})}
    assert [s["sessio"] for s in _export(lti, mode, _professor(lti))["sessions"]] == [mine]
    assert {s["sessio"] for s in _export(lti, mode, ADMIN)["sessions"]} == {mine} | others


@pytest.mark.parametrize("mode", MODES)
def test_a_student_exports_nothing(lti: TestClient, mode: str) -> None:
    for headers in (entered(lti), {}):
        assert lti.get(f"/api/professor/exportacio/{mode}", headers=headers).status_code == 403


@pytest.mark.parametrize("mode", MODES)
def test_the_export_names_nobody(lti: TestClient, mode: str) -> None:
    _start(lti, mode, entered(lti, lis_person_name_full="Nom Cognom", user_id="platform-user-77"))
    text = lti.get(f"/api/professor/exportacio/{mode}", headers=_professor(lti)).text
    assert "Cognom" not in text and "platform-user-77" not in text


@pytest.mark.parametrize("mode", MODES)
def test_pages_follow_each_other(lti: TestClient, mode: str) -> None:
    student = entered(lti)
    ids = {_start(lti, mode, student) for _ in range(3)}
    professor = _professor(lti)
    first = _export(lti, mode, professor, limit=2)
    rest = _export(lti, mode, professor, limit=2, despres=first["seguent"])
    found = [s["sessio"] for s in first["sessions"] + rest["sessions"]]
    assert len(found) == 3 and set(found) == ids and rest["seguent"] is None


def test_a_period_is_asked_for_with_its_time_zone(lti: TestClient) -> None:
    _start(lti, "tutor", entered(lti))
    professor = _professor(lti)
    assert _export(lti, "tutor", professor, des_de="2020-01-01T00:00:00+01:00")["sessions"]
    assert not _export(lti, "tutor", professor, des_de="2999-01-01T00:00:00Z")["sessions"]
    assert not _export(lti, "tutor", professor, fins=datetime(2020, 1, 1, tzinfo=UTC).isoformat())["sessions"]


@pytest.mark.parametrize(
    "params",
    [
        {"des_de": "ahir"},
        {"des_de": "2026-12-01T00:00:00"},  # no time zone
        {"des_de": "2026-12-02T00:00:00Z", "fins": "2026-12-01T00:00:00Z"},
        {"despres": "no és cap cursor"},
        {"limit": 0},
        {"limit": 51},
    ],
)
def test_a_malformed_request_is_a_422(lti: TestClient, params: dict[str, object]) -> None:
    out = lti.get("/api/professor/exportacio/tutor", headers=_professor(lti), params=params)  # type: ignore[arg-type]
    assert out.status_code == 422


def test_exports_are_rate_limited(lti: TestClient) -> None:
    lti.app.state.tutor.export_limiter = RateLimiter(per_minute=2)
    professor = _professor(lti)
    assert [lti.get("/api/professor/exportacio/tutor", headers=professor).status_code for _ in range(3)] == [
        200,
        200,
        429,
    ]
