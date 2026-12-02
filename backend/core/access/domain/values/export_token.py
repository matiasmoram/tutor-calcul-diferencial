import hashlib
import re
import secrets

from core.shared.domain.checked_value import CheckedStr

# The dot is in no access token, so a key is told apart from one by its start.
EXPORT_PREFIX = "exp."


class ExportToken(CheckedStr):
    """The secret of an export key. Its prefix tells it apart from an access token, and from anything else if it is ever
    found where it should not be. Only its digest is stored."""

    PATTERN = re.compile(re.escape(EXPORT_PREFIX) + r"[A-Za-z0-9_-]{43}")

    @classmethod
    def generate(cls) -> "ExportToken":
        return cls(EXPORT_PREFIX + secrets.token_urlsafe(32))

    def digest(self) -> str:
        return hashlib.sha256(self.encode()).hexdigest()
