from core.mistakes.application.statistics_reader import MistakeStatisticsReader
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.services.statistics import mistake_statistics
from core.mistakes.domain.values.mistake_practice import GradedMarks, MistakePractice, PlantedMistake
from core.shared.domain.ids import ParticipantId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import Period
from core.shared.llm.client import Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.session_wiring import Wiring
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ACTIVITY, ANNA, BERNAT

HERE = ReviewScope.of_activity(ACTIVITY)


def _marks(score: int, false_positives: int = 0, **kinds: bool) -> GradedMarks:
    return GradedMarks(
        score=score,
        false_positives=false_positives,
        mistakes=[PlantedMistake(kind=k, found=found) for k, found in kinds.items()],
    )


def _practice(*submissions: GradedMarks, source: str = "t2-4c", who: ParticipantId | None = ANNA.participant_id):
    return MistakePractice(source_id=source, participant_id=who, opened_at=1.0, submissions=list(submissions))


def test_every_session_weighs_the_same_however_many_parts_it_has() -> None:
    found = mistake_statistics([_practice(_marks(0), _marks(100), _marks(50)), _practice(_marks(100))])
    assert found.score == 75 and len(found.visits) == 2


def test_nothing_handed_in_is_opened_and_has_no_score() -> None:
    found = mistake_statistics([_practice()])
    assert (found.opened, found.visits, found.score, found.sources) == (1, [], None, [])


def test_kinds_come_by_how_many_were_missed() -> None:
    found = mistake_statistics(
        [
            _practice(_marks(50, 2, calcul=True, hipotesi=False)),
            _practice(_marks(50, 1, calcul=False, hipotesi=False), who=BERNAT.participant_id),
        ]
    )
    assert [(k.kind, k.found, k.total) for k in found.kinds] == [("hipotesi", 0, 2), ("calcul", 1, 2)]
    assert (found.found, found.total, found.false_positives) == (1, 4, 3)
    [source] = found.sources
    assert (source.sessions, source.students, source.found, source.total) == (2, 2, 1, 4)


def test_each_document_has_its_own_figures_and_the_most_practised_comes_first() -> None:
    found = mistake_statistics(
        [
            _practice(_marks(100, calcul=True), source="T2.12"),
            _practice(_marks(20, calcul=False)),
            _practice(_marks(40, calcul=False)),
        ]
    )
    assert [(s.source_id, s.sessions, s.students, s.score, s.found, s.total) for s in found.sources] == [
        ("t2-4c", 2, 1, 30, 0, 2),
        ("T2.12", 1, 1, 100, 1, 1),
    ]


async def test_stored_sessions_are_read_with_what_was_found_and_missed(
    session_provider: SQLModelSessionProvider,
) -> None:
    w = Wiring(session_provider)
    whole = await w.start("sencer")
    mistake, *others = (await w.exercises.get((await w.sessions.get(whole)).exercise_id)).mistakes
    note = Annotation(id="meva", fragment=mistake.fragment, start=mistake.start, end=mistake.end, comment="aquí")
    verdict = {"anotacio": "a1", "error": mistake.id, "explicacio": "correcta", "feedback": "Sí."}
    graded = Wiring(
        session_provider,
        ScriptedLLMClient({Stage.MISTAKES_GRADING: [{"avaluacions": [verdict], "resum": "Bé."}]}),
    )
    await graded.whole.grade(whole, [note], ANNA)
    parts = await w.start("per_parts", BERNAT)
    await w.parts.grade(parts, 2, [], BERNAT)
    await w.start("sencer", None)

    found = await MistakeStatisticsReader(w.sessions).read(HERE, Period())
    assert others and (found.opened, len(found.visits), found.found) == (2, 2, 1)
    assert found.total > found.found and found.kinds[0].found < found.kinds[0].total
    assert (await MistakeStatisticsReader(w.sessions).read(ReviewScope.everything(), Period())).opened == 3
    assert (await MistakeStatisticsReader(w.sessions).read(HERE, Period(until=1.0))).opened == 0
