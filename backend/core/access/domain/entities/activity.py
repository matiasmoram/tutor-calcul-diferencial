from pydantic import BaseModel

from core.shared.domain.ids import ActivityId


class Activity(BaseModel):
    """An activity of a course of a learning platform that opens this tool."""

    id: ActivityId
    platform: str
    resource_link_id: str
    context_id: str
    title: str
    created_at: float

    @classmethod
    def open(cls, platform: str, resource_link_id: str, context_id: str, title: str, now: float) -> "Activity":
        return cls(
            id=ActivityId.generate(),
            platform=platform,
            resource_link_id=resource_link_id,
            context_id=context_id,
            title=title,
            created_at=now,
        )
