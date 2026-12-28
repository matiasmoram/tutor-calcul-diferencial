"""The environment rules of `Config`: a supported provider, and what a production start (RENDER set) requires."""

import pytest

from settings import LLM_PROVIDERS, Config, api_key_variable

KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "LITELLM_API_KEY",
    "LAMB_API_KEY",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "RENDER",
        "DATABASE_URL",
        "LLM_PROVIDER",
        "LITELLM_BASE_URL",
        "LAMB_BASE_URL",
        "LAMB_ASSISTANTS",
        "LTI_CONSUMER_KEY",
        "LTI_SECRET",
        "LTI_PREVIOUS_SECRET",
        "PUBLIC_BASE_URL",
        "TUTOR_PRODUCCIO",
        "TUTOR_ACCES",
        "TUTOR_CLAU_PROFESSOR",
        "TUTOR_DEMO",
        *KEYS,
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("TUTOR_SYMPY_WORKER_MEMORY_MB", raising=False)


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch) -> None:
    """Everything a production start needs; each test removes one piece."""
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:secret@db.example:6543/postgres")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "key")


def test_the_provider_defaults_to_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Config().LLM_PROVIDER == "openai"
    monkeypatch.setenv("LLM_PROVIDER", "")
    assert Config().LLM_PROVIDER == "openai"
    monkeypatch.setenv("LLM_PROVIDER", "OpenRouter")
    assert Config().LLM_PROVIDER == "openrouter"


@pytest.mark.parametrize(("name", "value"), [("TUTOR_ACCES", "ltii"), ("TUTOR_GENERACIO", "ningu")])
def test_a_misspelt_policy_is_refused_and_not_taken_for_the_open_one(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=f"{name}='{value}'"):
        Config()


def test_the_daily_limits_are_off_unless_set(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("TUTOR_GENERATIONS_PER_DAY", "TUTOR_ANSWERS_PER_DAY"):
        monkeypatch.delenv(name, raising=False)
    assert Config().GENERATIONS_PER_DAY is None and Config().ANSWERS_PER_DAY is None
    monkeypatch.setenv("TUTOR_GENERATIONS_PER_DAY", "5")
    monkeypatch.setenv("TUTOR_ANSWERS_PER_DAY", "")
    assert Config().GENERATIONS_PER_DAY == 5 and Config().ANSWERS_PER_DAY is None


@pytest.mark.parametrize("name", ["TUTOR_GENERATIONS_PER_DAY", "TUTOR_ANSWERS_PER_DAY"])
@pytest.mark.parametrize("value", ["0", "-1", "2.5", "cinc"])
def test_a_daily_limit_that_is_no_limit_is_refused(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=f"{name}='{value}'"):
        Config()


def test_an_unknown_provider_is_refused_naming_the_supported_ones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "opneai")
    with pytest.raises(ValueError, match="LLM_PROVIDER='opneai'") as error:
        Config()
    assert all(provider in str(error.value) for provider in LLM_PROVIDERS)


@pytest.mark.parametrize("provider", LLM_PROVIDERS)
def test_each_provider_reads_its_own_key(monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    assert api_key_variable(Config()) == f"{provider.upper()}_API_KEY"


def test_locally_only_a_missing_key_is_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TUTOR_DEMO", "1")  # no DATABASE_URL, no professor key: fine on a laptop
    assert Config().startup_problems() == ["OPENAI_API_KEY is not set (LLM_PROVIDER=openai)"]
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert Config().startup_problems() == []


@pytest.mark.usefixtures("production")
def test_a_complete_production_configuration_has_no_problem() -> None:
    config = Config()
    assert config.PRODUCTION and config.startup_problems() == []


@pytest.mark.usefixtures("production")
@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"OPENAI_API_KEY": None}, "OPENAI_API_KEY is not set (LLM_PROVIDER=openai)"),
        ({"LLM_PROVIDER": "openrouter"}, "OPENROUTER_API_KEY is not set (LLM_PROVIDER=openrouter)"),
        ({"DATABASE_URL": None}, "DATABASE_URL is not set"),
        ({"TUTOR_CLAU_PROFESSOR": None}, "TUTOR_CLAU_PROFESSOR is not set"),
        ({"TUTOR_DEMO": "1"}, "TUTOR_DEMO=1 is for local use only"),
    ],
)
def test_production_names_each_missing_or_unsafe_setting(
    monkeypatch: pytest.MonkeyPatch, change: dict[str, str | None], problem: str
) -> None:
    for name, value in change.items():
        if value is None:
            monkeypatch.delenv(name)
        else:
            monkeypatch.setenv(name, value)
    [found] = Config().startup_problems()
    assert found.startswith(problem)


def test_a_litellm_proxy_needs_its_key_and_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "litellm")
    assert Config().startup_problems() == [
        "LITELLM_API_KEY is not set (LLM_PROVIDER=litellm)",
        "LITELLM_BASE_URL is not set (LLM_PROVIDER=litellm)",
    ]
    monkeypatch.setenv("LITELLM_API_KEY", "sk-proxy")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://127.0.0.1:4000/v1")
    assert Config().startup_problems() == []


LTI = {"LTI_CONSUMER_KEY": "atenea", "LTI_SECRET": "secret", "PUBLIC_BASE_URL": "https://tutor.example.edu"}


def test_launches_are_off_by_default_and_on_with_the_whole_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert Config().launch_url is None and Config().startup_problems() == []
    for name, value in LTI.items():
        monkeypatch.setenv(name, value)
    assert Config().launch_url == "https://tutor.example.edu/lti/launch" and Config().startup_problems() == []


@pytest.mark.parametrize("missing", LTI)
def test_half_a_launch_configuration_is_a_problem(monkeypatch: pytest.MonkeyPatch, missing: str) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    for name, value in LTI.items():
        if name != missing:
            monkeypatch.setenv(name, value)
    assert Config().launch_url is None
    [problem] = Config().startup_problems()
    assert missing in problem and "secret" not in problem


@pytest.mark.usefixtures("production")
def test_in_production_launches_need_https(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in (LTI | {"PUBLIC_BASE_URL": "http://tutor.example.edu"}).items():
        monkeypatch.setenv(name, value)
    [problem] = Config().startup_problems()
    assert problem.startswith("PUBLIC_BASE_URL must be https")


def test_production_is_render_or_said_so(monkeypatch: pytest.MonkeyPatch) -> None:
    assert not Config().PRODUCTION
    monkeypatch.setenv("TUTOR_PRODUCCIO", "1")
    assert Config().PRODUCTION and Config().startup_problems()
    monkeypatch.setenv("TUTOR_PRODUCCIO", "0")
    assert not Config().PRODUCTION
    monkeypatch.setenv("RENDER", "true")  # on Render it cannot be turned off
    assert Config().PRODUCTION


def test_demo_mode_is_ignored_and_reported_where_students_enter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TUTOR_DEMO", "1")
    assert Config().DEMO_MODE and Config().startup_problems() == []
    for name, value in LTI.items():
        monkeypatch.setenv(name, value)
    [problem] = Config().startup_problems()
    assert not Config().DEMO_MODE and problem.startswith("TUTOR_DEMO=1 is ignored")


@pytest.mark.parametrize("url", ["https://example.edu/tutor", "https://example.edu/tutor/"])
def test_the_public_url_has_no_path(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    """The pages are served from the root: a launch would open another application."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    for name, value in (LTI | {"PUBLIC_BASE_URL": url}).items():
        monkeypatch.setenv(name, value)
    [problem] = Config().startup_problems()
    assert problem.startswith("PUBLIC_BASE_URL must have no path")


def test_the_secrets_of_a_launch_are_the_current_one_and_the_previous(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in LTI.items():
        monkeypatch.setenv(name, value)
    assert Config().lti_secrets == ["secret"]
    monkeypatch.setenv("LTI_PREVIOUS_SECRET", "old")
    assert Config().lti_secrets == ["secret", "old"]


def test_access_is_open_unless_it_is_closed_to_the_platform(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Config().ACCESS_POLICY == "obert"
    monkeypatch.setenv("TUTOR_ACCES", "LTI")
    assert Config().ACCESS_POLICY == "lti"
    monkeypatch.setenv("TUTOR_ACCES", "ningú")
    with pytest.raises(ValueError, match="TUTOR_ACCES"):
        Config()


def test_access_from_the_platform_only_needs_its_launches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TUTOR_ACCES", "lti")
    [problem] = Config().startup_problems()
    assert problem.startswith("TUTOR_ACCES=lti")
    for name, value in LTI.items():
        monkeypatch.setenv(name, value)
    assert Config().startup_problems() == []


def test_the_sympy_worker_memory_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Config().SYMPY_WORKER_MEMORY_MB == 256
    monkeypatch.setenv("TUTOR_SYMPY_WORKER_MEMORY_MB", "0")
    assert Config().SYMPY_WORKER_MEMORY_MB == 0
