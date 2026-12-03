from typing import Protocol

from core.access.domain.values.launch_request import LaunchRequest


class LaunchAuthenticator(Protocol):
    def is_authentic(self, request: LaunchRequest) -> bool:
        """Whether a learning platform that shares a secret with the tool signed exactly this request."""
        ...
