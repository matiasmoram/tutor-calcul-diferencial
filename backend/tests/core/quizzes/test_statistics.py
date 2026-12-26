from core.quizzes.application.answers_grader import AnswersGraderInput
from core.quizzes.application.quiz_session_starter import QuizSessionStarterInput
from core.quizzes.application.statistics_reader import QuizStatisticsReader
from core.quizzes.domain.entities.grading import Justification, QuizGrading, StatementGrading, StatementSolution
from core.quizzes.domain.services.statistics import MISSED_STATEMENTS, quiz_statistics
from core.quizzes.domain.values.quiz_id import QuizId
from core.quizzes.domain.values.quiz_practice import GradedQuiz, JudgedAnswer, QuizPractice
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.shared.domain.ids import ParticipantId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.domain.paging import Period
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.quizzes.builders import QUIZ_ID, answers_grader, quiz, starter
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ACTIVITY, ANNA, BERNAT

HERE = ReviewScope.of_activity(ACTIVITY)
RIGHT, UNJUSTIFIED, WRONG = (True, True), (True, False), (False, False)


def _practice(
    grade: int, *answers: tuple[bool, bool], source: str = "tema-2", who: ParticipantId | None = ANNA.participant_id
) -> QuizPractice:
    judged = [JudgedAnswer(statement_id=f"a{i}", correct=c, justified=j) for i, (c, j) in enumerate(answers, 1)]
    return QuizPractice(
        source_id=source,
        quiz_id=QuizId(QUIZ_ID),
        participant_id=who,
        opened_at=1.0,
        graded=GradedQuiz(grade=grade, answers=judged),
    )


def test_a_right_verdict_without_its_reason_counts_apart() -> None:
    found = quiz_statistics([_practice(60, RIGHT, UNJUSTIFIED, WRONG), _practice(100, RIGHT, source="T2.12")])
    assert (found.grade, found.correct, found.justified, found.total) == (80, 3, 2, 4)
    assert [(s.source_id, s.sessions, s.grade, s.correct, s.justified, s.total) for s in found.sources] == [
        ("T2.12", 1, 100, 1, 1, 1),
        ("tema-2", 1, 60, 2, 1, 3),
    ]


def test_only_a_right_verdict_with_a_right_reason_is_justified() -> None:
    def graded(id_: str, correct: bool, justification: Justification) -> StatementGrading:
        solution = StatementSolution(counterexample="", solution="", key_ideas=[], theory=[], checks=[])
        return StatementGrading(
            id=id_, answer="cert", verdict="cert" if correct else "fals", correct=correct, justification=justification,
            feedback="", cas_note="", student_checks=[], ideas_present=[], hint_used=False, points=0, solution=solution,
        )  # fmt: skip

    statements = [graded("a1", True, "correcta"), graded("a2", True, "parcial"), graded("a3", False, "correcta")]
    found = GradedQuiz.of(QuizGrading(grade=50, correct=2, total=3, statements=statements, summary="", call=None))
    assert [(a.statement_id, a.correct, a.justified) for a in found.answers] == [
        ("a1", True, True),
        ("a2", True, False),
        ("a3", False, False),
    ]


def test_the_statements_most_missed_come_first_and_the_others_do_not_come() -> None:
    found = quiz_statistics([_practice(50, RIGHT, WRONG, WRONG), _practice(80, RIGHT, WRONG, RIGHT)])
    assert [(m.statement_id, m.missed, m.answers) for m in found.missed] == [("a2", 2, 2), ("a3", 1, 2)]


def test_the_list_of_missed_statements_is_short() -> None:
    assert len(quiz_statistics([_practice(0, *[WRONG] * (MISSED_STATEMENTS + 3))]).missed) == MISSED_STATEMENTS


async def test_stored_sessions_are_read_with_the_text_of_what_was_missed(
    session_provider: SQLModelSessionProvider,
) -> None:
    quizzes = SQLModelQuizRepository(session_provider)
    await quizzes.save(quiz())

    async def start(owner: SessionOwner | None):
        request = QuizSessionStarterInput(source_id="tema-2", difficulty="facil", owner=owner)
        return (await starter(session_provider).start(request)).session.id

    sid = await start(ANNA)
    await answers_grader(ScriptedLLMClient({}), session_provider).grade(sid, AnswersGraderInput(answers=[]), ANNA)
    await start(BERNAT)
    await start(None)
    reader = QuizStatisticsReader(quizzes, SQLModelQuizSessionRepository(session_provider))
    report = await reader.read(HERE, Period())
    assert (report.statistics.opened, report.statistics.grade) == (2, 0)
    assert [v.participant_id for v in report.statistics.visits] == [ANNA.participant_id]
    assert [m.statement.id for m in report.missed] == [s.id for s in quiz().statements][:MISSED_STATEMENTS]
    assert {m.source_id for m in report.missed} == {"tema-2"}
    assert (await reader.read(ReviewScope.everything(), Period())).statistics.opened == 3
    assert (await reader.read(HERE, Period(until=1.0))).statistics.opened == 0
