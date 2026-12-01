"""What a launch must say to be let in, and the role it grants."""

import pytest

from core.access.domain.exceptions import LaunchRejectedException
from core.access.domain.services.launch_rules import LAUNCH_WINDOW_S, check_fresh, read_launch, role_of
from tests.core.access.builders import NOW, launch_request


def test_a_launch_says_who_enters_which_activity() -> None:
    launch = read_launch(launch_request())
    assert (launch.platform, launch.user_id, launch.role) == ("atenea.example.edu", "4821", "student")
    assert (launch.resource_link_id, launch.context_id) == ("90210", "771")
    assert launch.title == "Tutor de Càlcul Diferencial"


def test_no_name_or_email_is_kept_even_if_the_platform_sends_them() -> None:
    request = launch_request(
        lis_person_name_full="Nom Cognom", lis_person_contact_email_primary="nom.cognom@example.edu"
    )
    kept = read_launch(request).model_dump_json()
    assert "Cognom" not in kept and "nom.cognom" not in kept


@pytest.mark.parametrize("field", ["user_id", "resource_link_id", "tool_consumer_instance_guid"])
@pytest.mark.parametrize("value", [None, "", "   "])
def test_a_launch_without_its_identifiers_is_rejected(field: str, value: str | None) -> None:
    with pytest.raises(LaunchRejectedException) as e:
        read_launch(launch_request(**{field: value}))
    assert field in e.value.reason


@pytest.mark.parametrize(
    "change", [{"lti_message_type": "ContentItemSelectionRequest"}, {"lti_version": "1.3.0"}, {"lti_version": None}]
)
def test_only_an_lti_1_basic_launch_is_accepted(change: dict[str, str | None]) -> None:
    with pytest.raises(LaunchRejectedException):
        read_launch(launch_request(**change))


def test_an_overlong_identifier_is_rejected_and_an_overlong_title_is_cut() -> None:
    with pytest.raises(LaunchRejectedException):
        read_launch(launch_request(user_id="x" * 256))
    assert len(read_launch(launch_request(resource_link_title="t" * 1000)).title) == 200


@pytest.mark.parametrize("value", ["user\x00id", "línia\nnova"])
def test_an_identifier_with_control_characters_is_rejected(value: str) -> None:
    with pytest.raises(LaunchRejectedException):
        read_launch(launch_request(user_id=value))


@pytest.mark.parametrize("age", [0, LAUNCH_WINDOW_S, -LAUNCH_WINDOW_S])
def test_a_recent_launch_is_fresh(age: float) -> None:
    check_fresh(launch_request(), NOW + age)


@pytest.mark.parametrize("age", [LAUNCH_WINDOW_S + 1, -LAUNCH_WINDOW_S - 1])
def test_an_old_launch_or_one_from_the_future_is_rejected(age: float) -> None:
    with pytest.raises(LaunchRejectedException):
        check_fresh(launch_request(), NOW + age)


@pytest.mark.parametrize("timestamp", [None, "", "ahir", "1e999", "١٢٣"])
def test_a_launch_without_a_readable_timestamp_is_rejected(timestamp: str | None) -> None:
    with pytest.raises(LaunchRejectedException):
        check_fresh(launch_request(oauth_timestamp=timestamp), NOW)


@pytest.mark.parametrize(
    "roles",
    [
        "Instructor",
        "instructor",
        "Learner,Instructor",
        "urn:lti:role:ims/lis/Instructor",
        "urn:lti:role:ims/lis/TeachingAssistant/Grader",
        "Instructor,urn:lti:sysrole:ims/lis/Administrator",
    ],
)
def test_a_teaching_role_in_the_course_is_a_professor(roles: str) -> None:
    assert role_of(roles) == "professor"


@pytest.mark.parametrize(
    "roles",
    [
        "",
        "Learner",
        "urn:lti:role:ims/lis/Learner/Instructor",
        "ContentDeveloper",
        # Roles elsewhere say nothing about this course: a lecturer enrolled as a student is a student here.
        "Learner,urn:lti:instrole:ims/lis/Instructor",
        "urn:lti:sysrole:ims/lis/Administrator",
        "NotAnInstructor",
    ],
)
def test_anyone_else_is_a_student(roles: str) -> None:
    assert role_of(roles) == "student"
