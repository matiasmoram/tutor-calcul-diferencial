"""Over HTTP: a session opened by a student is nobody else's, in the three modes, and TUTOR_ACCES=lti closes the tool
to whoever does not enter from the platform."""

import base64

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from apps.tutor_api.rate_limiter import RateLimiter
from core.shared.llm.client import JsonObject, Stage
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient

PHOTO = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode()
STARTS: dict[str, tuple[str, JsonObject]] = {
    "tutor": ("/api/sessions", {"exercici_id": "t2-4c"}),
    "errades": ("/api/errades/sessions", {"exercici_id": "t2-4c"}),
    "errades per parts": ("/api/errades/sessions", {"exercici_id": "t3-3", "format": "per_parts"}),
    "afirmacions": ("/api/afirmacions/sessions", {"font": "T2.12", "dificultat": "facil"}),
}
# Everything that can be done with a session once it is open.
ACTIONS: list[tuple[str, str, JsonObject | None]] = [  # no body: it is read
    ("tutor", "/api/sessions/{id}", None),
    ("tutor", "/api/sessions/{id}/missatges", {"text": "hola"}),
    ("tutor", "/api/sessions/{id}/transcripcio", {"imatge": PHOTO}),
    ("errades", "/api/errades/sessions/{id}", None),
    ("errades", "/api/errades/sessions/{id}/correccio", {"anotacions": []}),
    ("errades per parts", "/api/errades/sessions/{id}/parts/1/pista", {}),
    ("errades per parts", "/api/errades/sessions/{id}/parts/1/correccio", {"anotacions": []}),
    ("afirmacions", "/api/afirmacions/sessions/{id}", None),
    ("afirmacions", "/api/afirmacions/sessions/{id}/pista/a1", {}),
    ("afirmacions", "/api/afirmacions/sessions/{id}/correccio", {"respostes": []}),
]


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return accept_launches(api, monkeypatch)


def _start(api: TestClient, mode: str, headers: dict[str, str]) -> str:
    url, body = STARTS[mode]
    out = api.post(url, json=body, headers=headers)
    assert out.status_code == 200, out.text
    return out.json()["session_id"]


def _act(api: TestClient, url: str, body: JsonObject | None, headers: dict[str, str]) -> Response:
    return api.request("GET" if body is None else "POST", url, json=body, headers=headers)


def test_the_actions_cover_every_route_on_a_session(api: TestClient) -> None:
    routes = {
        path.replace("{session_id}", "{id}").replace("{part}", "1").replace("{statement_id}", "a1")
        for path in api.app.openapi()["paths"]
        if "{session_id}" in path and not path.startswith("/api/professor/")
    }
    assert routes == {url for _, url, _ in ACTIONS}


@pytest.mark.parametrize(("mode", "url", "body"), ACTIONS, ids=[a[1] for a in ACTIONS])
def test_a_session_is_unknown_to_anyone_but_the_student_who_opened_it(
    lti: TestClient, scripted_llm: ScriptedLLMClient, mode: str, url: str, body: JsonObject | None
) -> None:
    session = url.format(id=_start(lti, mode, entered(lti)))
    for stranger in (entered(lti, user_id="9999"), entered(lti, resource_link_id="another activity"), {}):
        out = _act(lti, session, body, stranger)
        assert out.status_code == 404 and out.json()["detail"] == "Sessió desconeguda"
    assert not scripted_llm.requests


@pytest.mark.parametrize(("mode", "url", "body"), ACTIONS, ids=[a[1] for a in ACTIONS])
def test_an_anonymous_session_is_unknown_to_whoever_entered(
    lti: TestClient, scripted_llm: ScriptedLLMClient, mode: str, url: str, body: JsonObject | None
) -> None:
    session = url.format(id=_start(lti, mode, {}))
    for stranger in (entered(lti), entered(lti, roles="Instructor")):
        assert _act(lti, session, body, stranger).status_code == 404
    assert not scripted_llm.requests


def test_a_professor_does_not_write_in_the_session_of_their_student(lti: TestClient) -> None:
    sid = _start(lti, "tutor", entered(lti))
    professor = entered(lti, user_id="prof", roles="Instructor")
    assert lti.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=professor).status_code == 404


def test_the_student_goes_on_from_another_tab(lti: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    sid = _start(lti, "tutor", entered(lti))
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json()).then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    out = lti.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}, headers=entered(lti))
    assert out.json()["missatge"] == "Què has provat?"


def test_open_access_still_works_without_the_platform(api: TestClient) -> None:
    for mode in STARTS:
        assert _start(api, mode, {})


@pytest.fixture
def only_lti(lti: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("TUTOR_ACCES", "lti")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    lti.app.state.tutor.config.__init__()
    return lti


@pytest.mark.parametrize("mode", STARTS)
def test_with_access_from_the_platform_only_nobody_else_opens_a_session(only_lti: TestClient, mode: str) -> None:
    url, body = STARTS[mode]
    refused = only_lti.post(url, json=body)
    assert refused.status_code == 401 and "Atenea" in refused.json()["detail"]
    assert _start(only_lti, mode, entered(only_lti))
    assert _start(only_lti, mode, {"X-Clau-Professor": "secret"})  # whoever runs the tool


def test_the_course_content_stays_open(only_lti: TestClient) -> None:
    for url in ("/api/config", "/api/llistes", "/api/teoria", "/api/contraexemples", "/health"):
        assert only_lti.get(url).status_code == 200


def test_the_viewer_learns_whether_they_must_enter_from_the_platform(only_lti: TestClient) -> None:
    assert only_lti.get("/api/config").json()["cal_entrar"] is True
    assert only_lti.get("/api/config", headers=entered(only_lti)).json()["cal_entrar"] is False


def test_a_class_behind_one_address_does_not_share_one_budget(lti: TestClient) -> None:
    lti.app.state.tutor.limiter = RateLimiter(per_minute=2)
    url, body = STARTS["tutor"]
    anna, bernat = entered(lti), entered(lti, user_id="9999")
    assert [lti.post(url, json=body, headers=anna).status_code for _ in range(3)] == [200, 200, 429]
    assert lti.post(url, json=body, headers=bernat).status_code == 200


def test_whoever_may_not_enter_spends_nothing_of_the_class(only_lti: TestClient) -> None:
    only_lti.app.state.tutor.global_limiter = RateLimiter(per_minute=1)
    url, body = STARTS["errades"]
    assert [only_lti.post(url, json=body).status_code for _ in range(3)] == [401, 401, 401]
    assert only_lti.post(url, json=body, headers=entered(only_lti)).status_code == 200
