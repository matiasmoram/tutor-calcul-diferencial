"""LTI launches against the running app, and the headers a launched browser sends."""

import itertools
import re
import time
from urllib.parse import urlencode

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.core.access.builders import CONSUMER_KEY, SECRET, signed_fields

_nonces = itertools.count()


def accept_launches(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("LTI_CONSUMER_KEY", CONSUMER_KEY)
    monkeypatch.setenv("LTI_SECRET", SECRET)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://tutor.example.edu/")
    api.app.state.tutor.config.__init__()  # re-read the environment
    return api


def launch(client: TestClient, **changes: str | None) -> httpx.Response:
    defaults: dict[str, str | None] = {"oauth_timestamp": str(int(time.time())), "oauth_nonce": f"n-{next(_nonces)}"}
    return client.post(
        "/lti/launch",
        content=urlencode(signed_fields(**(defaults | changes))),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )


def token(response: httpx.Response) -> str:
    [found] = re.findall(r'setItem\("tokenEntrada", "([A-Za-z0-9_-]{43})"\)', response.text)
    return found


def entered(client: TestClient, **changes: str | None) -> dict[str, str]:
    """The headers of a browser that entered through a launch."""
    return {"Authorization": f"Bearer {token(launch(client, **changes))}"}
