"""The table of docs/access.md, without HTTP: what each kind of viewer may do."""

import pytest

from core.access.domain.entities.access import Access
from core.access.domain.exceptions import AccessRequiredException, ProfessorsOnlyException
from core.access.domain.values.access_token import AccessToken
from core.access.domain.values.role import Role
from core.access.domain.values.viewer import Viewer
from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import ReviewScope
from tests.core.access.builders import NOW


def _entered(role: Role) -> Access:
    return Access.grant(AccessToken.generate(), ParticipantId.generate(), ActivityId.generate(), role, NOW)


STUDENT, PROFESSOR = _entered("student"), _entered("professor")
VIEWERS = {
    "anonymous": Viewer(operator=False, access=None),
    "student": Viewer(operator=False, access=STUDENT),
    "professor": Viewer(operator=False, access=PROFESSOR),
    "operator": Viewer(operator=True, access=None),
}


@pytest.mark.parametrize(
    ("viewer", "solutions", "setup", "generates", "must_enter_under_lti"),
    [
        ("anonymous", False, False, False, True),
        ("student", False, False, False, False),
        ("professor", True, False, False, False),
        ("operator", True, True, True, False),
    ],
)
def test_what_each_viewer_may_do(
    viewer: str, solutions: bool, setup: bool, generates: bool, must_enter_under_lti: bool
) -> None:
    v = VIEWERS[viewer]
    assert (v.sees_solutions, v.sees_model_setup, v.may_generate("professor")) == (solutions, setup, generates)
    assert v.must_enter("lti") == must_enter_under_lti and not v.must_enter("obert")
    assert v.may_generate("tothom")


def test_whose_the_sessions_are() -> None:
    assert VIEWERS["student"].session_owner("lti") == STUDENT.owner
    assert VIEWERS["anonymous"].session_owner("obert") is None
    assert VIEWERS["operator"].session_owner("lti") is None
    with pytest.raises(AccessRequiredException):
        VIEWERS["anonymous"].session_owner("lti")


def test_whose_sessions_each_viewer_reviews() -> None:
    assert VIEWERS["operator"].review_scope() == ReviewScope.everything()
    assert VIEWERS["professor"].review_scope() == ReviewScope.of_activity(PROFESSOR.activity_id)
    for nobody in ("anonymous", "student"):
        with pytest.raises(ProfessorsOnlyException):
            VIEWERS[nobody].review_scope()


def test_the_key_of_whoever_runs_the_tool_wins_over_an_activity() -> None:
    assert Viewer(operator=True, access=STUDENT).review_scope() == ReviewScope.everything()
