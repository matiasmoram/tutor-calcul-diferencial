from fastapi import Query
from fastapi.exceptions import RequestValidationError
from pydantic import AwareDatetime, ValidationError

from core.shared.domain.paging import Period


def requested_period(
    since: AwareDatetime | None = Query(None, alias="des_de"), until: AwareDatetime | None = Query(None, alias="fins")
) -> Period:
    """Dates carry their time zone: a day does not start at the same instant everywhere."""
    try:
        return Period(since=since.timestamp() if since else None, until=until.timestamp() if until else None)
    except ValidationError as e:
        raise RequestValidationError(e.errors()) from e
