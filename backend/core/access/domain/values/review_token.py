import hashlib
import re
import secrets

from core.shared.domain.checked_value import CheckedStr

# The dot is in no access token, so a key is told apart from one by its start.
REVIEW_PREFIX = "rev."


class ReviewToken(CheckedStr):
    """The secret of a review key. Its prefix tells it apart from an access token, and from anything else if it is ever
    found where it should not be. Only its digest is stored."""

    PATTERN = re.compile(re.escape(REVIEW_PREFIX) + r"[A-Za-z0-9_-]{43}")

    @classmethod
    def generate(cls) -> "ReviewToken":
        return cls(REVIEW_PREFIX + secrets.token_urlsafe(32))

    def digest(self) -> str:
        return hashlib.sha256(self.encode()).hexdigest()
