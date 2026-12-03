"""POST /lti/launch, and what the token it hands to the browser opens."""

import re
import time
from urllib.parse import quote, urlencode

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.core.access.builders import CONSUMER_KEY, SECRET, signed_fields


@pytest.fixture
def lti(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LTI_CONSUMER_KEY", CONSUMER_KEY)
    monkeypatch.setenv("LTI_SECRET", SECRET)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://tutor.example.edu/")
    api.app.state.tutor.config.__init__()  # re-read the environment
    return api


def _launch(client: TestClient, **changes: str | None) -> httpx.Response:
    fields = signed_fields(**({"oauth_timestamp": str(int(time.time()))} | changes))
    return client.post(
        "/lti/launch",
        content=urlencode(fields),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )


def _token(response: httpx.Response) -> str:
    [found] = re.findall(r'setItem\("tokenEntrada", "([A-Za-z0-9_-]{43})"\)', response.text)
    return found


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_a_launch_answers_with_a_page_that_keeps_the_token_and_opens_the_app(lti: TestClient) -> None:
    response = _launch(lti)
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    token = _token(response)
    # Not in an address: it would stay in the history, and a link could plant someone else's.
    assert "location" not in response.headers and f"#{token}" not in response.text and f"={token}" not in response.text
    assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers


def test_the_page_of_a_launch_runs_its_own_script_and_nothing_else(lti: TestClient) -> None:
    response = _launch(lti)
    policy = response.headers["content-security-policy"]
    [nonce] = re.findall(r"script-src 'nonce-([A-Za-z0-9_-]+)'", policy)
    assert "default-src 'none'" in policy and f'<script nonce="{nonce}">' in response.text
    assert response.headers["referrer-policy"] == "no-referrer"
    assert nonce not in _launch(lti, oauth_nonce="another").headers["content-security-policy"]


def test_the_launch_still_works_with_the_previous_secret_while_it_is_being_changed(
    lti: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LTI_SECRET", "el secret nou")
    monkeypatch.setenv("LTI_PREVIOUS_SECRET", SECRET)
    lti.app.state.tutor.config.__init__()
    assert _launch(lti).status_code == 200
    monkeypatch.delenv("LTI_PREVIOUS_SECRET")
    lti.app.state.tutor.config.__init__()
    assert _launch(lti, oauth_nonce="n-2").status_code == 401


def test_leaving_ends_the_access_on_the_server_too(lti: TestClient) -> None:
    mine, other = _bearer(_token(_launch(lti))), _bearer(_token(_launch(lti, oauth_nonce="n-2")))
    assert lti.delete("/api/acces", headers=mine).status_code == 204
    assert lti.get("/api/config", headers=mine).status_code == 401
    assert lti.get("/api/config", headers=other).status_code == 200  # the same student in another tab
    assert lti.delete("/api/acces").status_code == 204  # nobody to leave


def test_demo_mode_is_off_once_students_can_enter(lti: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Demo mode makes everyone whoever runs the tool."""
    monkeypatch.setenv("TUTOR_DEMO", "1")
    lti.app.state.tutor.config.__init__()
    assert lti.get("/api/config").json()["panell_professor"] is False
    assert lti.get("/api/professor/sessions").status_code == 403


def test_the_token_says_which_activity_was_entered_and_as_what(lti: TestClient) -> None:
    body = lti.get("/api/config", headers=_bearer(_token(_launch(lti)))).json()
    assert body["acces"] == {"rol": "alumne", "activitat": "Tutor de Càlcul Diferencial"}
    body = lti.get("/api/config", headers=_bearer(_token(_launch(lti, oauth_nonce="n-2", roles="Instructor")))).json()
    assert body["acces"]["rol"] == "professor"


def test_without_a_token_there_is_no_access(lti: TestClient) -> None:
    assert lti.get("/api/config").json()["acces"] is None


@pytest.mark.parametrize("header", ["Bearer inventat", "Bearer " + "A" * 43, "Bearer ", "Basic abc", "abc"])
def test_a_token_that_opens_nothing_is_a_401_that_says_what_to_do(lti: TestClient, header: str) -> None:
    response = lti.get("/api/config", headers={"Authorization": header})
    assert response.status_code == 401 and "Atenea" in response.json()["detail"]


def test_a_forged_launch_gets_a_page_that_gives_no_clue(lti: TestClient) -> None:
    fields = signed_fields(secret="un altre secret", oauth_timestamp=str(int(time.time())))
    response = lti.post("/lti/launch", data=fields, follow_redirects=False)
    assert response.status_code == 401 and response.headers["content-type"].startswith("text/html")
    assert "signature" not in response.text and "location" not in response.headers


def test_a_launch_sent_twice_is_let_in_once(lti: TestClient) -> None:
    assert [_launch(lti).status_code for _ in range(2)] == [200, 401]


@pytest.mark.parametrize("body", [b"", b"\xff\xfe", b"a=1&a=2", b"%zz=%", b"&&&=", b"user_id=%00"])
def test_a_body_that_is_no_launch_is_rejected(lti: TestClient, body: bytes) -> None:
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    assert lti.post("/lti/launch", content=body, headers=headers).status_code == 401


def test_spaces_are_understood_however_the_platform_encodes_them(lti: TestClient) -> None:
    fields = signed_fields(oauth_timestamp=str(int(time.time())), resource_link_title="Càlcul + límits & més")
    body = "&".join(f"{quote(k, safe='')}={quote(v, safe='')}" for k, v in fields.items())
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    response = lti.post("/lti/launch", content=body, headers=headers, follow_redirects=False)
    assert lti.get("/api/config", headers=_bearer(_token(response))).json()["acces"]["activitat"] == (
        "Càlcul + límits & més"
    )


@pytest.mark.parametrize("missing", ["LTI_CONSUMER_KEY", "LTI_SECRET", "PUBLIC_BASE_URL"])
def test_without_the_whole_configuration_no_launch_is_accepted(
    lti: TestClient, monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    monkeypatch.delenv(missing)
    lti.app.state.tutor.config.__init__()
    assert _launch(lti).status_code == 404
