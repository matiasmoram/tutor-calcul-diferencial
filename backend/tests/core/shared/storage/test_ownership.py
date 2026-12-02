import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core.shared.storage.ownership import stored_owner
from core.shared.storage.session_provider import SQLModelSessionProvider

HALVES = [("a" * 32, None), (None, "b" * 32)]


@pytest.mark.parametrize(("participant", "activity"), HALVES)
def test_half_an_owner_is_never_read_as_nobody(participant: str | None, activity: str | None) -> None:
    """Nobody's session is reachable by anyone."""
    with pytest.raises(ValueError):
        stored_owner(participant, activity)


@pytest.mark.parametrize("table", ["tutor_sessions", "mistake_sessions", "quiz_sessions"])
@pytest.mark.parametrize(("participant", "activity"), HALVES)
async def test_half_an_owner_is_never_stored(
    session_provider: SQLModelSessionProvider, table: str, participant: str | None, activity: str | None
) -> None:
    rows = {
        "tutor_sessions": "exercise_id, updated_at, closed, version, state, history) VALUES ('t2-4c', 1, false, 0, '{}', '[]'",
        "mistake_sessions": "source_kind, source_id, exercise_id, difficulty) VALUES ('problema', 't2-4c', 'x', 'normal'",
        "quiz_sessions": "source_id, difficulty, quiz_id, hints_used, updated_at, version) VALUES ('tema-2', 'facil', 'x', '[]', 1, 0",
    }
    columns, values = rows[table].split(") VALUES (")
    with pytest.raises(IntegrityError, match="ck_"):
        async with session_provider.engine.begin() as db:
            await db.execute(
                text(
                    f"INSERT INTO {table} (id, created_at, participant_id, activity_id, {columns})"
                    f" VALUES ('{'0' * 32}', 1, :participant, :activity, {values})"
                ),
                {"participant": participant, "activity": activity},
            )
