"""A quiz session belongs to whoever opened it: to anyone else it does not exist."""

import pytest

from core.quizzes.application.answers_grader import AnswersGraderInput
from core.quizzes.application.quiz_session_starter import QuizSessionStarterInput
from core.quizzes.domain.exceptions import QuizSessionNotFoundException
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.client import Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.quizzes.builders import ANSWERS, answers_grader, hints, quiz, starter
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ANNA, STRANGERS


async def _session(provider: SQLModelSessionProvider, owner: SessionOwner | None = ANNA) -> SessionId:
    await SQLModelQuizRepository(provider).save(quiz())
    request = QuizSessionStarterInput(source_id="tema-2", difficulty="facil", owner=owner)
    return (await starter(provider).start(request)).session.id


async def test_a_started_session_is_stored_with_its_owner(session_provider: SQLModelSessionProvider) -> None:
    sessions = SQLModelQuizSessionRepository(session_provider)
    assert (await sessions.get(await _session(session_provider))).owner == ANNA
    assert (await sessions.get(await _session(session_provider, None))).owner is None


async def test_the_owner_sees_hints_and_grades(session_provider: SQLModelSessionProvider) -> None:
    sid = await _session(session_provider)
    assert (await hints(session_provider).reveal(sid, "a1", ANNA)).hint == "p"
    grader = answers_grader(ScriptedLLMClient({}), session_provider)
    assert (await grader.grade(sid, AnswersGraderInput(answers=[]), ANNA)).grade == 0
    assert await grader.cited_theory(sid, ANNA) is not None


@pytest.mark.parametrize("stranger", STRANGERS)
async def test_a_stranger_gets_no_hint_no_grading_and_no_solutions(
    session_provider: SQLModelSessionProvider, stranger: SessionOwner | None
) -> None:
    sid = await _session(session_provider)
    llm = ScriptedLLMClient({})
    grader = answers_grader(llm, session_provider)
    with pytest.raises(QuizSessionNotFoundException):
        await hints(session_provider).reveal(sid, "a1", stranger)
    with pytest.raises(QuizSessionNotFoundException):
        await grader.grade(sid, ANSWERS, stranger)
    with pytest.raises(QuizSessionNotFoundException):
        await grader.cited_theory(sid, stranger)
    stored = await SQLModelQuizSessionRepository(session_provider).get(sid)
    assert llm.calls(Stage.QUIZ_GRADING) == 0 and not stored.graded and not stored.hints_used


async def test_a_stranger_does_not_read_a_grading_already_made(session_provider: SQLModelSessionProvider) -> None:
    sid = await _session(session_provider)
    grader = answers_grader(ScriptedLLMClient({}), session_provider)
    await grader.grade(sid, AnswersGraderInput(answers=[]), ANNA)
    with pytest.raises(QuizSessionNotFoundException):
        await grader.grade(sid, AnswersGraderInput(answers=[]), None)
