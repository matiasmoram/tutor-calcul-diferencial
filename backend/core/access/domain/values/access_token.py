import hashlib
import re
import secrets

from core.shared.domain.checked_value import CheckedStr


class AccessToken(CheckedStr):
    """The secret a browser holds after a launch. Only its digest is stored: a leaked database opens no session."""

    PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")

    @classmethod
    def generate(cls) -> "AccessToken":
        return cls(secrets.token_urlsafe(32))

    def digest(self) -> str:
        return hashlib.sha256(self.encode()).hexdigest()
