"""POST and DELETE /api/professor/clau: a key for a professor's program, good for the export of one activity only."""

import pytest
from fastapi.testclient import TestClient

from tests.apps.tutor_api.launches import accept_launches, entered

EXPORT = "/api/professor/exportacio/tutor"
ADMIN = {"X-Clau-Professor": "secret"}


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("TUTOR_DEMO")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "secret")
    return accept_launches(api, monkeypatch)


def _professor(api: TestClient, **changes: str) -> dict[str, str]:
    return entered(api, **({"user_id": "prof", "roles": "Instructor"} | changes))


def _key(api: TestClient, professor: dict[str, str]) -> dict[str, str]:
    out = api.post("/api/professor/clau", headers=professor)
    assert out.status_code == 200 and out.headers["cache-control"] == "no-store"
    return {"Authorization": f"Bearer {out.json()['clau']}"}


def _start(api: TestClient, headers: dict[str, str]) -> str:
    return api.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=headers).json()["session_id"]


def test_a_key_exports_its_activity_and_nothing_else(lti: TestClient) -> None:
    mine = _start(lti, entered(lti))
    _start(lti, entered(lti, resource_link_id="another activity"))
    _start(lti, {})
    key = _key(lti, _professor(lti))
    assert [s["sessio"] for s in lti.get(EXPORT, headers=key).json()["sessions"]] == [mine]


def test_a_key_opens_nothing_but_the_export(lti: TestClient) -> None:
    key = _key(lti, _professor(lti))
    assert lti.get("/api/config", headers=key).status_code == 401
    assert lti.get("/api/professor/sessions", headers=key).status_code == 401
    assert lti.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=key).status_code == 401
    assert lti.post("/api/professor/clau", headers=key).status_code == 401


def test_only_a_professor_of_an_activity_gets_one(lti: TestClient) -> None:
    for headers in (entered(lti), {}):
        assert lti.post("/api/professor/clau", headers=headers).status_code == 403
        assert lti.delete("/api/professor/clau", headers=headers).status_code == 403
    # Whoever runs the tool has their own key already, and it belongs to no activity.
    assert lti.post("/api/professor/clau", headers=ADMIN).status_code == 403


def test_a_revoked_or_replaced_key_says_what_to_do(lti: TestClient) -> None:
    professor = _professor(lti)
    first = _key(lti, professor)
    second = _key(lti, professor)
    assert lti.get(EXPORT, headers=first).status_code == 401
    assert lti.get(EXPORT, headers=second).status_code == 200
    assert lti.delete("/api/professor/clau", headers=professor).status_code == 204
    refused = lti.get(EXPORT, headers=second)
    assert refused.status_code == 401 and "clau" in refused.json()["detail"]
