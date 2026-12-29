"""What a student may use in a day: counted from what is stored, plus what is in progress."""

import asyncio

import pytest

from core.access.application.allowance_keeper import AllowanceKeeper
from core.access.domain.entities.access import Access
from core.access.domain.exceptions import (
    AllowanceInUseException,
    AllowanceSpentException,
    AnswersSpentException,
    GenerationsSpentException,
)
from core.access.domain.values.access_token import AccessToken
from core.access.domain.values.role import Role
from core.access.domain.values.viewer import Viewer
from core.shared.domain.ids import ActivityId, ExerciseId, ParticipantId
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.values.transcription import Transcription
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from tests.core.access.builders import NOW, FixedClock

PHOTO = Transcription(text="", legibility="bona", content="buit", doubts=[])


def _entered(role: Role = "student") -> Viewer:
    access = Access.grant(AccessToken.generate(), ParticipantId.generate(), ActivityId.generate(), role, NOW)
    return Viewer(operator=False, access=access)


ANONYMOUS = Viewer(operator=False, access=None)


class Uses:
    """The stored uses: who and when."""

    def __init__(self) -> None:
        self.stored: list[tuple[ParticipantId | None, float]] = []
        self.queries = 0

    async def count(self, participant_id: ParticipantId | None, since: float) -> int:
        self.queries += 1
        await asyncio.sleep(0)  # as a query does: others run meanwhile
        return sum(who == participant_id and at >= since for who, at in self.stored)


async def _use(keeper: AllowanceKeeper, uses: Uses, viewer: Viewer, clock: FixedClock) -> None:
    async with keeper.use(viewer):
        await asyncio.sleep(0)
        uses.stored.append((viewer.access.participant_id if viewer.access else None, clock.now()))


def _keeper(limit: int | None, uses: Uses, clock: FixedClock) -> AllowanceKeeper:
    return AllowanceKeeper(limit, [uses.count], GenerationsSpentException, clock)


async def test_without_a_limit_nothing_is_even_counted() -> None:
    uses, clock = Uses(), FixedClock()
    for _ in range(3):
        await _use(_keeper(None, uses, clock), uses, _entered(), clock)
    assert uses.queries == 0


async def test_professors_and_whoever_runs_the_tool_have_no_limit() -> None:
    uses, clock = Uses(), FixedClock()
    keeper = _keeper(1, uses, clock)
    for viewer in (_entered("professor"), Viewer(operator=True, access=None)):
        for _ in range(3):
            await _use(keeper, uses, viewer, clock)
    assert uses.queries == 0


async def test_each_student_has_their_own_allowance_until_the_day_changes() -> None:
    uses, clock = Uses(), FixedClock()
    keeper, anna = _keeper(2, uses, clock), _entered()
    await _use(keeper, uses, anna, clock)
    await _use(keeper, uses, anna, clock)
    with pytest.raises(AllowanceSpentException) as refused:
        await _use(keeper, uses, anna, clock)
    assert refused.value.error_code == 429
    await _use(keeper, uses, _entered(), clock)

    clock.time += refused.value.retry_after_s - 1
    with pytest.raises(AllowanceSpentException):
        await _use(keeper, uses, anna, clock)
    clock.time += 1
    await _use(keeper, uses, anna, clock)


async def test_the_uses_of_several_kinds_of_exercise_add_up() -> None:
    mistakes, quizzes, clock = Uses(), Uses(), FixedClock()
    keeper = AllowanceKeeper(2, [mistakes.count, quizzes.count], GenerationsSpentException, clock)
    anna = _entered()
    await _use(keeper, mistakes, anna, clock)
    await _use(keeper, quizzes, anna, clock)
    with pytest.raises(AllowanceSpentException):
        await _use(keeper, quizzes, anna, clock)


async def test_visitors_who_did_not_enter_share_one_allowance() -> None:
    uses, clock = Uses(), FixedClock()
    keeper = _keeper(1, uses, clock)
    await _use(keeper, uses, ANONYMOUS, clock)
    with pytest.raises(AllowanceSpentException, match="Entra-hi"):
        await _use(keeper, uses, ANONYMOUS, clock)
    await _use(keeper, uses, _entered(), clock)


async def test_a_failed_use_costs_nothing() -> None:
    uses, clock = Uses(), FixedClock()
    keeper, anna = _keeper(1, uses, clock), _entered()
    for failure in (RuntimeError, asyncio.CancelledError):
        with pytest.raises(failure):
            async with keeper.use(anna):
                raise failure
    await _use(keeper, uses, anna, clock)


async def test_a_use_that_ends_while_another_is_counted_counts_once() -> None:
    uses, clock, anna = Uses(), FixedClock(), _entered()
    assert anna.access is not None
    ending, ended = asyncio.Event(), asyncio.Event()

    async def count(participant_id: ParticipantId | None, since: float) -> int:
        if ending.is_set() and not ended.is_set():  # the second one's: the first ends meanwhile
            await ended.wait()
        return await uses.count(participant_id, since)

    keeper = AllowanceKeeper(2, [count], GenerationsSpentException, clock)

    async def first() -> None:
        async with keeper.use(anna):
            await ending.wait()
            uses.stored.append((anna.access.participant_id, clock.now()))  # type: ignore[union-attr]
        ended.set()

    running = asyncio.create_task(first())
    await asyncio.sleep(0.01)
    second = asyncio.create_task(_use(keeper, uses, anna, clock))
    ending.set()
    await asyncio.wait_for(asyncio.gather(running, second), 10)
    assert len(uses.stored) == 2


async def test_what_is_only_in_progress_is_not_told_as_spent() -> None:
    uses, clock, anna = Uses(), FixedClock(), _entered()
    keeper = _keeper(1, uses, clock)
    async with keeper.use(anna):
        with pytest.raises(AllowanceInUseException, match="en curs") as refused:
            await _use(keeper, uses, anna, clock)
    assert refused.value.error_code == 429
    await _use(keeper, uses, anna, clock)  # that one stored nothing: it is free again


async def test_the_last_one_is_not_given_twice(session_provider: SQLModelSessionProvider) -> None:
    clock, anna = FixedClock(), _entered()
    assert anna.access is not None
    sessions = SQLModelTutorSessionRepository(session_provider)
    session = TutorSession.start(ExerciseId("t2-4c"), NOW, anna.access.owner)
    await sessions.add(session)
    keeper = AllowanceKeeper(3, [sessions.answers_since], AnswersSpentException, clock)

    async def photo(all_answered: asyncio.Barrier) -> None:
        try:
            async with keeper.use(anna):
                await all_answered.wait()  # none ends before every other one was let in or refused
                await sessions.add_transcription(session.id, PHOTO, clock.now())
        except AllowanceInUseException:
            await all_answered.wait()
            raise

    await photo(asyncio.Barrier(1))
    together = asyncio.Barrier(6)
    outcomes = await asyncio.gather(*(photo(together) for _ in range(6)), return_exceptions=True)
    assert outcomes.count(None) == 2
    assert all(o is None or isinstance(o, AllowanceInUseException) for o in outcomes)
    assert await sessions.answers_since(anna.access.participant_id, NOW) == 3


@pytest.mark.parametrize(
    ("refusal", "message"),
    [
        (
            GenerationsSpentException(5, True, 60),
            "Avui ja has generat 5 exercicis. Demà en podràs generar més; mentrestant pots fer els que ja hi ha.",
        ),
        (
            GenerationsSpentException(1, True, 60),
            "Avui ja has generat 1 exercici. Demà en podràs generar més; mentrestant pots fer els que ja hi ha.",
        ),
        (
            GenerationsSpentException(5, False, 60),
            "Avui ja s'han generat 5 exercicis sense entrar des d'Atenea. Entra-hi per generar-ne tu, "
            "o fes els que ja hi ha.",
        ),
        (
            GenerationsSpentException(1, False, 60),
            "Avui ja s'ha generat 1 exercici sense entrar des d'Atenea. Entra-hi per generar-ne tu, "
            "o fes els que ja hi ha.",
        ),
        (
            AnswersSpentException(40, True, 60),
            "Avui ja has fet servir totes les respostes i correccions del tutor (40). Demà podràs continuar.",
        ),
        (
            AnswersSpentException(40, False, 60),
            "Avui ja s'han fet servir totes les respostes i correccions del tutor (40) per a qui no entra des "
            "d'Atenea. Entra-hi per continuar.",
        ),
    ],
)
def test_the_student_reads_when_they_can_go_on(refusal: AllowanceSpentException, message: str) -> None:
    assert refusal.message == message
