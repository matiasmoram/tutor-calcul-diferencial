from core.access.domain.exceptions import ProfessorsOnlyException
from core.access.domain.values.viewer import Viewer
from core.shared.llm_calls.domain.llm_call import LLMCall
from core.shared.llm_calls.domain.repository import LLMCallRepository

MAX_CALLS = 500
MAX_SESSION_ID = 64


class SessionCallsReader:
    """Every model call of a session, failed ones too, newest first: for whoever runs the tool, to debug what a flag
    points at. The calls carry the solutions in their answers (and the prompts when TUTOR_LOG_PROMPTS=1), so nobody
    else reads them, not even a professor of the activity."""

    def __init__(self, calls: LLMCallRepository) -> None:
        self._calls = calls

    async def read(self, viewer: Viewer, session_id: str) -> list[LLMCall]:
        if not viewer.operator:
            raise ProfessorsOnlyException()
        return await self._calls.of_session(session_id[:MAX_SESSION_ID], MAX_CALLS)
