from typing import Any, Protocol

from sqlalchemy import and_, or_
from sqlmodel import SQLModel, col
from sqlmodel.sql.expression import Select, SelectOfScalar

from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest, Period


class SessionColumns(Protocol):
    """The columns every session table has."""

    id: str
    created_at: float
    activity_id: str | None


def within[Q: Select[Any] | SelectOfScalar[Any]](
    query: Q, table: type[SessionColumns], scope: ReviewScope, period: Period
) -> Q:
    """The sessions of the scope opened in the period."""
    opened = col(table.created_at)
    if scope.activity_id is not None:
        query = query.where(col(table.activity_id) == scope.activity_id)
    if period.since is not None:
        query = query.where(opened >= period.since)
    if period.until is not None:
        query = query.where(opened < period.until)
    return query


def page_of[R: SQLModel](
    query: SelectOfScalar[R], table: type[SessionColumns], scope: ReviewScope, request: PageRequest
) -> SelectOfScalar[R]:
    """The sessions of the scope after the request's cursor, oldest first, one past its limit (so the reader knows
    whether there is another page)."""
    opened, session_id = col(table.created_at), col(table.id)
    query = within(query, table, scope, request.period)
    if (after := request.after) is not None:
        query = query.where(or_(opened > after.at, and_(opened == after.at, session_id > after.id)))
    return query.order_by(opened, session_id).limit(request.limit + 1)
