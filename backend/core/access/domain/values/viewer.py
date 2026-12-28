from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.access.domain.entities.access import Access
from core.access.domain.exceptions import AccessRequiredException, ProfessorsOnlyException
from core.shared.domain.ownership import ReviewScope, SessionOwner

type AccessPolicy = Literal["obert", "lti"]  # who may practise: anyone, or only who enters from the platform
type GenerationPolicy = Literal["professor", "tothom"]  # who may start a paid generation


class Viewer(BaseModel):
    """Who sends a request, and what that lets them do: the table of docs/access.md."""

    model_config = ConfigDict(frozen=True)

    operator: bool  # whoever runs the tool: the professor key, or demo mode
    access: Access | None  # the activity they entered from a learning platform, if they did

    @property
    def sees_solutions(self) -> bool:
        return self.operator or (self.access is not None and self.access.is_professor)

    def may_generate(self, policy: GenerationPolicy) -> bool:
        """Whoever runs the tool pays for a generation, so entering an activity as a professor is not enough."""
        return self.operator or policy == "tothom"

    @property
    def has_daily_limits(self) -> bool:
        """The daily limits are for students: not for a professor, nor for whoever runs the tool."""
        return not self.sees_solutions

    def must_enter(self, policy: AccessPolicy) -> bool:
        return policy == "lti" and self.access is None and not self.operator

    def session_owner(self, policy: AccessPolicy) -> SessionOwner | None:
        """Whose the sessions this viewer opens are; None, anonymous. Raises AccessRequiredException if they may not."""
        if self.must_enter(policy):
            raise AccessRequiredException()
        return self.access.owner if self.access else None

    def review_scope(self) -> ReviewScope:
        """Whose sessions this viewer may review. Raises ProfessorsOnlyException for a student or an anonymous one."""
        if self.operator:
            return ReviewScope.everything()
        if self.access is None or not self.access.is_professor:
            raise ProfessorsOnlyException()
        return ReviewScope.of_activity(self.access.activity_id)
