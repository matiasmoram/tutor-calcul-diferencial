import hmac
from collections.abc import Sequence
from typing import NamedTuple

from oauthlib.oauth1.rfc5849 import signature

from core.access.domain.ports import LaunchAuthenticator
from core.access.domain.values.launch_request import LaunchRequest


class _SignedRequest(NamedTuple):
    """What oauthlib reads of a request."""

    http_method: str
    uri: str
    params: list[tuple[str, str]]
    signature: str


class OAuth1LaunchAuthenticator(LaunchAuthenticator):
    """LTI 1.1 launches of one platform: OAuth 1.0a with HMAC-SHA1 (RFC 5849) over every posted field and the URL.

    Any of the `secrets` may sign: while one is being changed, the platform still holds the previous one. Freshness and
    replay are the use case's: a signature says who wrote a launch, not when it arrived."""

    def __init__(self, consumer_key: str, secrets: Sequence[str]) -> None:
        if not consumer_key or not secrets or not all(secrets):
            raise ValueError("a consumer key and a shared secret are required")
        self._consumer_key = consumer_key
        self._secrets = tuple(secrets)

    def is_authentic(self, request: LaunchRequest) -> bool:
        if request.field("oauth_signature_method") != "HMAC-SHA1":
            return False
        if not hmac.compare_digest(request.field("oauth_consumer_key").encode(), self._consumer_key.encode()):
            return False
        signed = _SignedRequest(
            http_method="POST",
            uri=request.url,
            params=[(k, v) for k, v in request.fields if k != "oauth_signature"],
            signature=request.field("oauth_signature"),
        )
        return any(signature.verify_hmac_sha1(signed, client_secret=s) for s in self._secrets)  # type: ignore[arg-type]
