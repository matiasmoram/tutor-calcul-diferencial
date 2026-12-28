from collections.abc import Awaitable, Callable
from typing import Protocol

from core.access.domain.values.launch_request import LaunchRequest
from core.shared.domain.ids import ParticipantId

# How many uses of one kind a participant (None: every visitor who did not enter) has stored since an instant.
type UseCounter = Callable[[ParticipantId | None, float], Awaitable[int]]


class LaunchAuthenticator(Protocol):
    def is_authentic(self, request: LaunchRequest) -> bool:
        """Whether a learning platform that shares a secret with the tool signed exactly this request."""
        ...
