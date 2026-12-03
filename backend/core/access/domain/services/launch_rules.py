"""What a launch must say (LTI 1.1) to be let in, and the role it grants."""

import re

from core.access.domain.exceptions import LaunchRejectedException
from core.access.domain.values.launch import Launch
from core.access.domain.values.launch_request import LaunchRequest
from core.access.domain.values.role import Role

LAUNCH_WINDOW_S = 300.0  # older launches are refused, so a nonce only has to be remembered this long
MAX_IDENTIFIER = 255
MAX_TITLE = 200

# Roles in the course itself: a bare name, or the full name of a course role with an optional sub-role. A role in the
# institution or in the platform says nothing about this course.
COURSE_ROLE = re.compile(r"(?:urn:lti:role:ims/lis/)?(\w+)(?:/\w+)?", re.IGNORECASE)
TEACHING_ROLES = frozenset({"instructor", "teachingassistant"})


def read_launch(request: LaunchRequest) -> Launch:
    """Raises LaunchRejectedException for anything but an LTI 1.1 launch with its identifiers."""
    if request.field("lti_message_type") != "basic-lti-launch-request" or request.field("lti_version") != "LTI-1p0":
        raise LaunchRejectedException("not an LTI 1.1 basic launch")
    return Launch(
        platform=_identifier(request, "tool_consumer_instance_guid"),
        user_id=_identifier(request, "user_id"),
        resource_link_id=_identifier(request, "resource_link_id"),
        context_id=_identifier(request, "context_id", required=False),
        title=_printable(request.field("resource_link_title"))[:MAX_TITLE],
        role=role_of(request.field("roles")),
    )


def check_fresh(request: LaunchRequest, now: float) -> None:
    timestamp = request.field("oauth_timestamp")
    if not re.fullmatch(r"[0-9]{1,12}", timestamp):
        raise LaunchRejectedException("unreadable oauth_timestamp")
    if abs(now - int(timestamp)) > LAUNCH_WINDOW_S:
        raise LaunchRejectedException("oauth_timestamp outside the window")


def nonce_of(request: LaunchRequest) -> str:
    return _identifier(request, "oauth_nonce")


def role_of(roles: str) -> Role:
    names = [m.group(1).lower() for r in roles.split(",") if (m := COURSE_ROLE.fullmatch(r.strip()))]
    return "professor" if TEACHING_ROLES.intersection(names) else "student"


def _identifier(request: LaunchRequest, name: str, required: bool = True) -> str:
    value = request.field(name)
    if required and not value:
        raise LaunchRejectedException(f"missing {name}")
    if len(value) > MAX_IDENTIFIER or value != _printable(value):
        raise LaunchRejectedException(f"unusable {name}")
    return value


def _printable(text: str) -> str:
    return "".join(c for c in text if c.isprintable())
