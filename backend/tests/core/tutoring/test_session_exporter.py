from sqlalchemy import text as sql

from core.shared.domain.ids import ActivityId, SessionId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.domain.paging import PageRequest, Period
from core.shared.llm.client import Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from core.tutoring.application.session_exporter import SessionExporter
from core.tutoring.application.turn_handler import TurnHandlerInput
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from tests.core.tutoring.builders import EX4C, OK, diagnosis_json, tutoring
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ACTIVITY, ANNA, BERNAT

HERE = ReviewScope.of_activity(ACTIVITY)
ELSEWHERE = SessionOwner(participant_id=ANNA.participant_id, activity_id=ActivityId.generate())


async def _stored(provider: SQLModelSessionProvider, at: float, owner: SessionOwner | None = ANNA) -> SessionId:
    session = TutorSession.start(EX4C.id, at, owner)
    await SQLModelTutorSessionRepository(provider).add(session)
    return session.id


def _exporter(provider: SQLModelSessionProvider) -> SessionExporter:
    return SessionExporter(SQLModelTutorSessionRepository(provider))


async def test_a_session_is_exported_with_its_turns(session_provider: SQLModelSessionProvider) -> None:
    llm = ScriptedLLMClient(
        {
            Stage.DIAGNOSIS: [diagnosis_json(), diagnosis_json()],
            Stage.REPLY: [{"text": "Què has provat?"}, {"text": "I ara?"}],
            Stage.GUARD: [OK, OK],
        }
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id, ANNA)).session.id
    for text in ("hola", "he provat rectes"):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text=text, requester=ANNA))
    page = await _exporter(session_provider).page(HERE, PageRequest())
    [work] = page.items
    assert work.session.id == sid and work.session.owner == ANNA
    assert [(x.number, x.student_text) for x in work.turns] == [(1, "hola"), (2, "he provat rectes")]
    assert page.next is None


async def test_a_session_left_without_a_word_is_exported_too(session_provider: SQLModelSessionProvider) -> None:
    sid = await _stored(session_provider, 1.0)
    [work] = (await _exporter(session_provider).page(HERE, PageRequest())).items
    assert work.session.id == sid and work.turns == []


async def test_only_the_scope_is_exported(session_provider: SQLModelSessionProvider) -> None:
    mine = {await _stored(session_provider, 1.0), await _stored(session_provider, 2.0, BERNAT)}
    others = {await _stored(session_provider, 3.0, ELSEWHERE), await _stored(session_provider, 4.0, None)}
    exporter = _exporter(session_provider)
    assert {w.session.id for w in (await exporter.page(HERE, PageRequest())).items} == mine
    everything = (await exporter.page(ReviewScope.everything(), PageRequest())).items
    assert {w.session.id for w in everything} == mine | others


async def test_pages_follow_each_other_without_gaps_or_repeats(session_provider: SQLModelSessionProvider) -> None:
    """Several sessions opened at the same instant included."""
    ids = {await _stored(session_provider, at) for at in (1.0, 2.0, 2.0, 2.0, 2.0, 3.0, 3.0)}
    exporter = _exporter(session_provider)
    seen: list[SessionId] = []
    request = PageRequest(limit=2)
    while True:
        page = await exporter.page(HERE, request)
        assert len(page.items) <= 2
        seen += [w.session.id for w in page.items]
        if page.next is None:
            break
        request = PageRequest(limit=2, after=page.next)
    assert len(seen) == 7 and set(seen) == ids


async def test_a_period_takes_its_start_and_leaves_its_end(session_provider: SQLModelSessionProvider) -> None:
    ids = [await _stored(session_provider, at) for at in (1.0, 2.0, 3.0)]
    page = await _exporter(session_provider).page(HERE, PageRequest(period=Period(since=2.0, until=3.0)))
    assert [w.session.id for w in page.items] == [ids[1]]


async def test_a_turn_whose_trace_no_longer_reads_is_left_out_and_counted(
    session_provider: SQLModelSessionProvider,
) -> None:
    """A trace written by an older version must not stop the export of everything after it."""
    llm = ScriptedLLMClient(
        {Stage.DIAGNOSIS: [diagnosis_json()] * 2, Stage.REPLY: [{"text": "Què has provat?"}] * 2, Stage.GUARD: [OK, OK]}
    )
    t = tutoring(llm, session_provider)
    sid = (await t.starter.start(EX4C.id, ANNA)).session.id
    for text in ("hola", "adéu"):
        await t.turns.handle(TurnHandlerInput(session_id=sid, text=text, requester=ANNA))
    async with session_provider.engine.begin() as db:
        await db.execute(sql("UPDATE tutor_turns SET trace = '{\"vell\": 1}' WHERE number = 1"))
    [work] = (await _exporter(session_provider).page(HERE, PageRequest())).items
    assert [x.student_text for x in work.turns] == ["adéu"] and work.unreadable_turns == 1
