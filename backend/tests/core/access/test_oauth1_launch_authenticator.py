"""The signature of a launch (OAuth 1.0a, HMAC-SHA1), checked against launches signed by hand in the builders."""

import pytest

from core.access.domain.values.launch_request import LaunchRequest
from core.access.infra.oauth1_launch_authenticator import OAuth1LaunchAuthenticator
from tests.core.access.builders import CONSUMER_KEY, SECRET, URL, launch_request, signed_fields

ATENEA = OAuth1LaunchAuthenticator(CONSUMER_KEY, [SECRET])


def test_a_launch_signed_with_the_shared_secret_is_authentic() -> None:
    assert ATENEA.is_authentic(launch_request())


@pytest.mark.parametrize(
    "value", ["Càlcul Diferencial: límits & derivades", "a+b=c %20 ~.-_", "", "línia\r\nnova", "日本語 😀"]
)
def test_any_text_in_a_field_is_signed_as_the_platform_signs_it(value: str) -> None:
    assert ATENEA.is_authentic(launch_request(resource_link_description=value))


@pytest.mark.parametrize("field", ["roles", "user_id", "resource_link_id", "oauth_timestamp", "oauth_nonce"])
def test_a_field_changed_after_signing_is_not_authentic(field: str) -> None:
    fields = signed_fields() | {field: "Instructor"}
    assert not ATENEA.is_authentic(LaunchRequest(url=URL, fields=list(fields.items())))


def test_a_field_added_after_signing_is_not_authentic() -> None:
    fields = [*signed_fields().items(), ("roles", "Instructor")]
    assert not ATENEA.is_authentic(LaunchRequest(url=URL, fields=fields))


def test_a_launch_meant_for_another_url_is_not_authentic() -> None:
    fields = signed_fields(url="https://altra-eina.example.edu/lti/launch")
    assert not ATENEA.is_authentic(LaunchRequest(url=URL, fields=list(fields.items())))


def test_another_secret_or_another_consumer_is_not_authentic() -> None:
    assert not ATENEA.is_authentic(launch_request(secret="un altre"))  # type: ignore[arg-type]
    assert not ATENEA.is_authentic(launch_request(oauth_consumer_key="algú altre"))


@pytest.mark.parametrize("method", ["PLAINTEXT", "RSA-SHA1", "HMAC-SHA256", "", None])
def test_only_hmac_sha1_is_accepted(method: str | None) -> None:
    assert not ATENEA.is_authentic(launch_request(oauth_signature_method=method))


@pytest.mark.parametrize("signature", [None, "", "no és base64", "AAAA"])
def test_a_launch_without_a_usable_signature_is_not_authentic(signature: str | None) -> None:
    fields = {k: v for k, v in signed_fields().items() if k != "oauth_signature"}
    if signature is not None:
        fields["oauth_signature"] = signature
    assert not ATENEA.is_authentic(LaunchRequest(url=URL, fields=list(fields.items())))


def test_a_tool_without_credentials_cannot_be_built() -> None:
    """An empty secret would accept launches signed with an empty secret."""
    for key, secrets in (("", [SECRET]), (CONSUMER_KEY, []), (CONSUMER_KEY, [""]), (CONSUMER_KEY, [SECRET, ""])):
        with pytest.raises(ValueError):
            OAuth1LaunchAuthenticator(key, secrets)


def test_any_of_its_secrets_signs() -> None:
    """While the secret is being changed, the platform may still hold the previous one."""
    changing = OAuth1LaunchAuthenticator(CONSUMER_KEY, ["el nou", SECRET])
    assert changing.is_authentic(launch_request())
    assert not OAuth1LaunchAuthenticator(CONSUMER_KEY, ["el nou"]).is_authentic(launch_request())


def test_the_secret_does_not_show_in_its_representation() -> None:
    assert SECRET not in repr(ATENEA)
