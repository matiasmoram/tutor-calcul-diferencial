from core.quizzes.application.answers_grader import AnswersGraderInput
from core.quizzes.application.quiz_session_exporter import QuizSessionExporter
from core.quizzes.application.quiz_session_starter import QuizSessionStarterInput
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.domain.paging import PageRequest
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.quizzes.builders import answers_grader, hints, quiz, starter
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ACTIVITY, ANNA, BERNAT

HERE = ReviewScope.of_activity(ACTIVITY)


async def _session(provider: SQLModelSessionProvider, owner: SessionOwner | None = ANNA) -> SessionId:
    await SQLModelQuizRepository(provider).save(quiz())
    request = QuizSessionStarterInput(source_id="tema-2", difficulty="facil", owner=owner)
    return (await starter(provider).start(request)).session.id


async def test_a_quiz_is_exported_with_its_hints_and_its_submission(session_provider: SQLModelSessionProvider) -> None:
    sid = await _session(session_provider)
    await hints(session_provider).reveal(sid, "a1", ANNA)
    await answers_grader(ScriptedLLMClient({}), session_provider).grade(sid, AnswersGraderInput(answers=[]), ANNA)
    exporter = QuizSessionExporter(SQLModelQuizSessionRepository(session_provider))
    [session] = (await exporter.page(HERE, PageRequest())).items
    assert session.id == sid and session.owner == ANNA and session.hints_used == ["a1"]
    assert session.submission is not None and session.submission.result.grade == 0


async def test_only_the_scope_is_exported_the_unfinished_sessions_included(
    session_provider: SQLModelSessionProvider,
) -> None:
    mine = {await _session(session_provider), await _session(session_provider, BERNAT)}
    anonymous = await _session(session_provider, None)
    exporter = QuizSessionExporter(SQLModelQuizSessionRepository(session_provider))
    page = await exporter.page(HERE, PageRequest())
    assert {s.id for s in page.items} == mine and all(s.submission is None for s in page.items)
    assert {s.id for s in (await exporter.page(ReviewScope.everything(), PageRequest())).items} == mine | {anonymous}


async def test_pages_follow_each_other(session_provider: SQLModelSessionProvider) -> None:
    """The fixed clock opens the three at the same instant."""
    ids = {await _session(session_provider) for _ in range(3)}
    exporter = QuizSessionExporter(SQLModelQuizSessionRepository(session_provider))
    first = await exporter.page(HERE, PageRequest(limit=2))
    rest = await exporter.page(HERE, PageRequest(limit=2, after=first.next))
    assert len(first.items) == 2 and {s.id for s in first.items + rest.items} == ids and rest.next is None
