"""scripts/lamb_assistants.py: which assistants the tutor needs, and what `sync` and `check` do with them."""

import pytest

from core.course.infra.yaml_course_source import YamlCourseSource
from core.mistakes.domain.services.sources import source_of
from core.mistakes.infra import prompts as mistakes
from core.quizzes.infra import prompts as quizzes
from core.shared.llm.infra.lamb.management import PROMPT_TEMPLATE, AssistantSpec, PublishedAssistant
from core.tutoring.infra import prompts as tutoring
from settings import BACKEND_DIR
from tests.scripts.loader import load_script

script = load_script("lamb_assistants")


class Account:
    """An AssistantManager whose LAMB keeps whatever it is given, or nothing."""

    def __init__(self, keeps: bool = True) -> None:
        self.saved: dict[str, PublishedAssistant] = {}
        self._keeps = keeps

    def held(self) -> dict[str, PublishedAssistant]:
        return dict(self.saved)

    def save(self, spec: AssistantSpec, held: PublishedAssistant | None) -> None:
        if self._keeps:
            number = held.id if held else len(self.saved) + 1
            self.saved[spec.name] = PublishedAssistant(
                number, f"6_{spec.name}", spec.system_prompt, PROMPT_TEMPLATE, spec.metadata(), published=True
            )


def test_every_system_prompt_has_its_assistant() -> None:
    """A prompt added to any activity must reach LAMB too."""
    modules = (mistakes, quizzes, tutoring)
    ours = {v for m in modules for k, v in vars(m).items() if k.endswith("_SYSTEM")}
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    for source in (source_of(course, "problema", "t6-5"), source_of(course, "teoria", "T6.8")):
        ours.add(mistakes.resolution_check_system(source))
    assert [s.system_prompt for s in script.catalogue() if s.name == "general"] == [""]
    assert ours == {s.system_prompt for s in script.catalogue() if s.name != "general"}


def test_the_names_are_unique_and_fit_in_lamb() -> None:
    """LAMB cuts long names without a word, and the assistant is never found again."""
    names = [script.PREFIX + s.name for s in script.catalogue()]
    assert len(set(names)) == len(names) and max(map(len, names)) <= 40


def test_a_student_and_a_generation_get_each_their_model() -> None:
    models = {s.name: s.model for s in script.catalogue("small", "large")}
    assert models["tutor_reply"] == models["tutor_transcription"] == models["afirmacions_grading"] == "small"
    assert models["afirmacions_generation"] == models["errades_parts_corruption"] == "large"


def test_only_two_assistants_read_images() -> None:
    assert {s.name for s in script.catalogue() if s.reads_images} == {"general", "tutor_transcription"}


def test_sync_saves_only_what_differs_and_prints_the_setting(capsys: pytest.CaptureFixture[str]) -> None:
    account = Account()
    assert script.run(account, script.catalogue(), sync=True) == 0
    assert "LAMB_ASSISTANTS=general=1," in capsys.readouterr().out
    assert script.run(account, script.catalogue("other"), sync=True) == 0
    changed = [line for line in capsys.readouterr().out.splitlines() if line.endswith(": llm")]
    assert len(changed) == sum(s.model == script.STUDENT_MODEL for s in script.catalogue())


def test_check_changes_nothing_and_fails_on_a_difference(capsys: pytest.CaptureFixture[str]) -> None:
    account = Account()
    assert script.run(account, script.catalogue(), sync=False) == 1
    assert account.saved == {} and "DIFFERS tutor_reply: missing" in capsys.readouterr().out


def test_a_sync_lamb_did_not_keep_fails() -> None:
    assert script.run(Account(keeps=False), script.catalogue(), sync=True) == 1
