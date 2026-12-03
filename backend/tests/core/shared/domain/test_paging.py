import pytest

from core.shared.domain.ids import SessionId
from core.shared.domain.paging import Cursor, Page, Period


def test_a_cursor_survives_the_trip_to_the_client_and_back() -> None:
    cursor = Cursor(at=1_796_000_000.123456, id=SessionId.generate())
    assert Cursor.parse(str(cursor)) == cursor


@pytest.mark.parametrize("raw", ["", "x", "1:", ":" + "0" * 32, "nan:" + "0" * 32, "inf:" + "0" * 32, "1:zz", "1:2:3"])
def test_a_malformed_cursor_is_refused(raw: str) -> None:
    with pytest.raises(ValueError):
        Cursor.parse(raw)


def test_a_page_points_at_the_next_one_only_if_there_is_more() -> None:
    cursors = [Cursor(at=float(i), id=SessionId.generate()) for i in range(3)]
    page = Page.of(cursors, limit=2, cursor_of=lambda c: c)
    assert page.items == cursors[:2] and page.next == cursors[1]
    last = Page.of(cursors[:2], limit=2, cursor_of=lambda c: c)
    assert last.items == cursors[:2] and last.next is None


def test_a_period_that_ends_before_it_starts_is_refused() -> None:
    with pytest.raises(ValueError):
        Period(since=2.0, until=1.0)
