from pydantic import BaseModel, ConfigDict

from core.access.domain.values.role import Role


class Launch(BaseModel):
    """A learning platform's statement that one of its users enters one activity with a role.

    Identifiers only: the name and the email a platform may send are deliberately not read."""

    model_config = ConfigDict(frozen=True)

    platform: str
    user_id: str  # the platform's own identifier of the user
    resource_link_id: str  # the activity, inside the platform
    context_id: str  # the course the activity is in ("" if the platform does not say)
    title: str  # of the activity
    role: Role
