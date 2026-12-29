from core.mistakes.application.mistake_session_exporter import MistakeSessionExporter
from core.mistakes.domain.entities.annotation import Annotation
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest
from core.shared.llm.client import Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.session_wiring import Wiring
from tests.fakes.llm import ScriptedLLMClient
from tests.owners import ACTIVITY, ANNA, BERNAT

HERE = ReviewScope.of_activity(ACTIVITY)


async def test_a_graded_document_is_exported_with_what_the_student_wrote(
    session_provider: SQLModelSessionProvider,
) -> None:
    verdict = {"anotacio": "a1", "error": "cap", "explicacio": "incorrecta", "feedback": "No."}
    w = Wiring(
        session_provider,
        ScriptedLLMClient({Stage.MISTAKES_GRADING: [{"avaluacions": [verdict], "resum": "Torna-hi."}]}),
    )
    sid = await w.start("sencer")
    note = Annotation(id="meva", fragment=1, start=0, end=5, comment="aquí falla")
    await w.whole.grade(sid, [note], ANNA)
    [work] = (await MistakeSessionExporter(w.sessions, w.asked_hints).page(HERE, PageRequest())).items
    [submission] = work.submissions
    assert work.session.id == sid and submission.part is None and submission.annotations == [note]
    assert submission.grading.false_positives == 1


async def test_a_session_per_parts_is_exported_part_by_part_with_its_hints(
    session_provider: SQLModelSessionProvider,
) -> None:
    w = Wiring(session_provider)
    sid = await w.start("per_parts")
    await w.hint(sid, 2, message="no ho veig")
    await w.parts.grade(sid, 2, [], ANNA)
    await w.parts.grade(sid, 3, [], ANNA)
    [work] = (await MistakeSessionExporter(w.sessions, w.asked_hints).page(HERE, PageRequest())).items
    assert [(s.part, s.hint_used) for s in work.submissions] == [(2, True), (3, False)]
    assert work.session.hinted_parts == [2]
    assert [(h.part, h.message, h.text) for h in work.hints] == [(2, "no ho veig", "pista 2")]


async def test_only_the_scope_is_exported_the_unfinished_sessions_included(
    session_provider: SQLModelSessionProvider,
) -> None:
    w = Wiring(session_provider)
    mine = {await w.start("sencer"), await w.start("per_parts", BERNAT)}
    anonymous = await w.start("sencer", None)
    exporter = MistakeSessionExporter(w.sessions, w.asked_hints)
    page = await exporter.page(HERE, PageRequest())
    assert {x.session.id for x in page.items} == mine and all(not x.submissions for x in page.items)
    everything = (await exporter.page(ReviewScope.everything(), PageRequest())).items
    assert {x.session.id for x in everything} == mine | {anonymous}
