"""POST /lti/launch, and what the token it hands to the browser opens."""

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
    return response.headers["location"].removeprefix("/#entrada=")


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_a_launch_sends_the_browser_to_the_app_with_its_token_in_the_fragment(lti: TestClient) -> None:
    response = _launch(lti)
    assert response.status_code == 303
    # The fragment never reaches a server: not the access log, not a proxy, not a Referer header.
    assert response.headers["location"].startswith("/#entrada=")
    assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers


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
    assert [_launch(lti).status_code for _ in range(2)] == [303, 401]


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
