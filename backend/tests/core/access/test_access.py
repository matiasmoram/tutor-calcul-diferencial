import pytest

from core.access.domain.entities.access import ACCESS_LIFETIME_S, Access
from core.access.domain.values.access_token import AccessToken
from core.shared.domain.ids import ActivityId, ParticipantId
from tests.core.access.builders import NOW


def test_tokens_are_long_random_and_url_safe() -> None:
    tokens = {AccessToken.generate() for _ in range(50)}
    assert len(tokens) == 50 and all(len(t) >= 43 and t.replace("-", "").replace("_", "").isalnum() for t in tokens)


@pytest.mark.parametrize("raw", ["", "curt", "x" * 43 + "!", "x" * 500])
def test_a_malformed_token_is_no_token(raw: str) -> None:
    with pytest.raises(ValueError):
        AccessToken(raw)


def test_an_access_keeps_the_digest_of_its_token_and_never_the_token() -> None:
    token = AccessToken.generate()
    access = Access.grant(token, ParticipantId.generate(), ActivityId.generate(), "student", NOW)
    assert access.token_digest == token.digest() and token not in access.model_dump_json()


def test_an_access_ends() -> None:
    access = Access.grant(AccessToken.generate(), ParticipantId.generate(), ActivityId.generate(), "student", NOW)
    assert access.is_live(NOW) and access.is_live(NOW + ACCESS_LIFETIME_S - 1)
    assert not access.is_live(NOW + ACCESS_LIFETIME_S)
