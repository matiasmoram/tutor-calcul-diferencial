"""LTI 1.1 launches as a platform sends them, signed here by hand (RFC 5849, section 3.4) and not with the library the
adapter verifies them with."""

import base64
import hashlib
import hmac
from urllib.parse import quote

from core.access.domain.values.launch_request import LaunchRequest
from core.shared.domain.clock import Clock

URL = "https://tutor.example.edu/lti/launch"
CONSUMER_KEY = "atenea"
SECRET = "un secret compartit"
NOW = 1_796_000_000.0

FIELDS = {
    "lti_message_type": "basic-lti-launch-request",
    "lti_version": "LTI-1p0",
    "tool_consumer_instance_guid": "atenea.example.edu",
    "user_id": "4821",
    "roles": "Learner",
    "context_id": "771",
    "resource_link_id": "90210",
    "resource_link_title": "Tutor de Càlcul Diferencial",
    "oauth_consumer_key": CONSUMER_KEY,
    "oauth_signature_method": "HMAC-SHA1",
    "oauth_timestamp": str(int(NOW)),
    "oauth_nonce": "n-1",
    "oauth_version": "1.0",
    "oauth_callback": "about:blank",
}


def signature(fields: dict[str, str], secret: str = SECRET, url: str = URL) -> str:
    pairs = sorted((quote(k, safe="~"), quote(v, safe="~")) for k, v in fields.items() if k != "oauth_signature")
    normalized = "&".join(f"{k}={v}" for k, v in pairs)
    base = "&".join(quote(part, safe="~") for part in ("POST", url, normalized))
    digest = hmac.new(f"{quote(secret, safe='~')}&".encode(), base.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


def signed_fields(secret: str = SECRET, url: str = URL, **changes: str | None) -> dict[str, str]:
    """The launch's form fields; a change to None leaves the field out."""
    fields = {k: v for k, v in (FIELDS | changes).items() if v is not None}
    return fields | {"oauth_signature": signature(fields, secret, url)}


def launch_request(**changes: str | None) -> LaunchRequest:
    return LaunchRequest(url=URL, fields=list(signed_fields(**changes).items()))


class FixedClock(Clock):
    """Stands at NOW until a test moves it."""

    def __init__(self) -> None:
        self.time = NOW

    def now(self) -> float:
        return self.time

    def monotonic(self) -> float:
        return self.time
