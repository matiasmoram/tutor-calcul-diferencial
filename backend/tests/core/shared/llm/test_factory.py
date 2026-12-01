import pytest

from core.shared.llm.client import Stage
from core.shared.llm.infra.factory import TIMEOUT_S, make_llm_client
from settings import Config


def test_openrouter_uses_its_own_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-openrouter")
    sdk = make_llm_client(Config())._client  # type: ignore[attr-defined]
    assert sdk.api_key == "sk-openrouter"


def test_openrouter_without_its_key_never_sends_the_openai_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY is not set"):
        make_llm_client(Config())


def test_a_missing_key_can_be_allowed_for_a_local_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert make_llm_client(Config(), allow_missing_key=True) is not None
    with pytest.raises(Exception, match="api_key"):
        make_llm_client(Config())


@pytest.fixture
def litellm(monkeypatch: pytest.MonkeyPatch) -> None:
    for stage in Stage:
        monkeypatch.delenv(f"TUTOR_MODEL_{stage.upper()}", raising=False)
        monkeypatch.delenv(f"TUTOR_EFFORT_{stage.upper()}", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "litellm")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.setenv("LITELLM_API_KEY", "sk-proxy")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1")
    monkeypatch.setenv("TUTOR_MODEL", "course-model")


@pytest.mark.usefixtures("litellm")
def test_litellm_calls_the_proxy_with_its_own_key() -> None:
    sdk = make_llm_client(Config())._client  # type: ignore[attr-defined]
    assert sdk.api_key == "sk-proxy"
    assert str(sdk.base_url).rstrip("/") == "http://127.0.0.1:4000/v1"


@pytest.mark.usefixtures("litellm")
def test_litellm_without_its_key_never_sends_the_openai_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LITELLM_API_KEY")
    with pytest.raises(ValueError, match="LITELLM_API_KEY is not set"):
        make_llm_client(Config())


@pytest.mark.usefixtures("litellm")
def test_litellm_without_a_base_url_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LITELLM_BASE_URL")
    with pytest.raises(ValueError, match="LITELLM_BASE_URL is not set"):
        make_llm_client(Config())


@pytest.mark.usefixtures("litellm")
def test_litellm_uses_the_proxy_model_names_and_sends_no_effort_unless_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR_MODEL_TRANSCRIPTION", "vision-model")
    monkeypatch.setenv("TUTOR_EFFORT_DIAGNOSIS", "low")
    stages = make_llm_client(Config())._stages  # type: ignore[attr-defined]
    assert stages[Stage.REPLY].model == "course-model"
    assert stages[Stage.TRANSCRIPTION].model == "vision-model"
    assert stages[Stage.REPLY].effort == ""
    assert stages[Stage.DIAGNOSIS].effort == "low"


@pytest.mark.usefixtures("litellm")
def test_litellm_needs_a_model_name_for_every_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TUTOR_MODEL")
    with pytest.raises(ValueError, match="set TUTOR_MODEL"):
        make_llm_client(Config())
    for stage in Stage:
        monkeypatch.setenv(f"TUTOR_MODEL_{stage.upper()}", f"model-{stage}")
    assert make_llm_client(Config()).model_for(Stage.GUARD) == "model-guard"


@pytest.mark.usefixtures("litellm")
def test_litellm_is_asked_once_more_and_a_dead_proxy_is_noticed_at_once() -> None:
    """The proxy retries its providers; what it cannot retry is a connection of ours that broke. Connecting to it is a
    matter of seconds, however long a model takes to answer."""
    sdk = make_llm_client(Config())._client  # type: ignore[attr-defined]
    assert sdk.max_retries == 1
    assert sdk.timeout.connect == 5 and sdk.timeout.read == TIMEOUT_S
