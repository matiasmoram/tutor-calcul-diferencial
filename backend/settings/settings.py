import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, cast
from urllib.parse import urlsplit

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
GENERATION_POLICIES = ("professor", "tothom")
ACCESS_POLICIES = ("obert", "lti")
# Each supported LLM_PROVIDER and the variable that holds its API key.
API_KEY_VARIABLES: Mapping[str, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    # Any LiteLLM proxy (LAMB's LLM access is one): its base URL is LITELLM_BASE_URL, its models are the proxy's names.
    "litellm": "LITELLM_API_KEY",
    # LAMB's published assistants: its URL is LAMB_BASE_URL, the assistants are LAMB_ASSISTANTS.
    "lamb": "LAMB_API_KEY",
}
LLM_PROVIDERS = tuple(API_KEY_VARIABLES)


class Config:
    """Process configuration from environment variables. Read only in composition roots (apps/, scripts/, fixtures)
    and in the infra factories they hand it to."""

    def __init__(self) -> None:
        self.DATABASE_URL: str = (
            os.getenv("DATABASE_URL") or f"sqlite+aiosqlite:///{(ROOT_DIR / 'data' / 'tutor.db').as_posix()}"
        )
        self.LLM_PROVIDER: str = (os.getenv("LLM_PROVIDER") or "openai").lower()
        if self.LLM_PROVIDER not in LLM_PROVIDERS:
            raise ValueError(f"LLM_PROVIDER={self.LLM_PROVIDER!r}: must be one of {LLM_PROVIDERS}")
        self.TUTOR_MODEL: str | None = os.getenv("TUTOR_MODEL") or None
        # LLM_PROVIDER=litellm: the proxy's OpenAI-compatible base URL, ending in /v1.
        self.LITELLM_BASE_URL: str | None = os.getenv("LITELLM_BASE_URL") or None
        # LLM_PROVIDER=lamb: LAMB's URL, ending in /v1, and the assistants, as scripts/lamb_assistants.py prints them.
        self.LAMB_BASE_URL: str | None = os.getenv("LAMB_BASE_URL") or None
        self.LAMB_ASSISTANTS: str | None = os.getenv("LAMB_ASSISTANTS") or None
        self.PROFESSOR_KEY: str | None = os.getenv("TUTOR_CLAU_PROFESSOR") or None
        # LTI 1.1 launches from a learning platform: the credentials shared with it and the URL students reach this
        # server at (the platform signs it). All three or none.
        self.LTI_CONSUMER_KEY: str | None = os.getenv("LTI_CONSUMER_KEY") or None
        self.LTI_SECRET: str | None = os.getenv("LTI_SECRET") or None
        self.PUBLIC_BASE_URL: str | None = (os.getenv("PUBLIC_BASE_URL") or "").rstrip("/") or None
        # The secret before LTI_SECRET, still accepted while the platform is told the new one.
        self.LTI_PREVIOUS_SECRET: str | None = os.getenv("LTI_PREVIOUS_SECRET") or None
        self.LOG_PROMPTS: bool = os.getenv("TUTOR_LOG_PROMPTS") == "1"
        # Without a professor key, solutions and traces are hidden from everyone unless demo mode is explicit. Demo mode
        # makes everyone whoever runs the tool, so it is off wherever students enter from a platform.
        self.DEMO_REQUESTED: bool = os.getenv("TUTOR_DEMO") == "1"
        self.DEMO_MODE: bool = self.DEMO_REQUESTED and self.launch_url is None
        # In production a missing setting refuses the start instead of a local default. The image says so itself
        # (TUTOR_PRODUCCIO=1 in the Dockerfile), and Render sets RENDER on its services.
        self.PRODUCTION: bool = bool(os.getenv("RENDER")) or os.getenv("TUTOR_PRODUCCIO") == "1"
        # Who may open a practice session: "obert" (default), anyone; "lti", only who enters from the learning platform
        # (and whoever holds the professor key).
        access = (os.getenv("TUTOR_ACCES") or "obert").lower()
        if access not in ACCESS_POLICIES:
            raise ValueError(f"TUTOR_ACCES={access!r}: must be one of {ACCESS_POLICIES}")
        self.ACCESS_POLICY: Literal["obert", "lti"] = cast(Literal["obert", "lti"], access)
        # Requests per client and minute to the endpoints that call a model (each one costs money).
        self.MODEL_REQUESTS_PER_MINUTE: int = int(os.getenv("TUTOR_MODEL_REQUESTS_PER_MINUTE", "20"))
        # The same, all clients together: a second line when many addresses share the budget (or fake one).
        self.MODEL_REQUESTS_PER_MINUTE_GLOBAL: int = int(os.getenv("TUTOR_MODEL_REQUESTS_PER_MINUTE_GLOBAL", "150"))
        # What each student may use in a day; None, the default, is no limit. Generations: exercises made for them, of
        # "Troba l'error" and "Cert o fals". Answers: the tutor's turns, transcribed photos and gradings.
        self.GENERATIONS_PER_DAY: int | None = _daily_limit("TUTOR_GENERATIONS_PER_DAY")
        self.ANSWERS_PER_DAY: int | None = _daily_limit("TUTOR_ANSWERS_PER_DAY")
        # Who may start a live generation of a "Troba l'error" document or a "Cert o fals" quiz (minutes and
        # cents each): "professor" (default; students get the stored ones) or "tothom".
        generation = os.getenv("TUTOR_GENERACIO", "professor").lower()
        if generation not in GENERATION_POLICIES:
            raise ValueError(f"TUTOR_GENERACIO={generation!r}: must be one of {GENERATION_POLICIES}")
        self.GENERATION_POLICY: Literal["professor", "tothom"] = cast(Literal["professor", "tothom"], generation)
        # Upper bound of one quiz generation, in seconds.
        self.QUIZ_GENERATION_DEADLINE_S: float = float(os.getenv("TUTOR_QUIZ_GENERATION_DEADLINE_S", "420"))
        # Upper bound of one "Troba l'error" document generation (every attempt and verification), in seconds.
        self.MISTAKES_GENERATION_DEADLINE_S: float = float(os.getenv("TUTOR_MISTAKES_GENERATION_DEADLINE_S", "300"))
        # sympy worker processes, each capped at SYMPY_WORKER_MEMORY_MB: 1 fits a 512 MB instance.
        self.SYMPY_WORKERS: int = int(os.getenv("TUTOR_SYMPY_WORKERS", "1"))
        # Address-space cap of each sympy worker, in MB (POSIX only; 0 = no cap).
        self.SYMPY_WORKER_MEMORY_MB: int = int(os.getenv("TUTOR_SYMPY_WORKER_MEMORY_MB") or "256")
        # Decide every authored counterexample at start-up so their verdicts are cached. Off by default: on a small
        # instance that sleeps when idle it costs minutes of CPU on every wake, competing with the first students.
        self.SYMPY_WARM_CACHE: bool = os.getenv("TUTOR_SYMPY_WARM_CACHE", "0") == "1"

    def stage_model(self, stage: str) -> str | None:
        return os.getenv(f"TUTOR_MODEL_{stage.upper()}") or None

    def stage_effort(self, stage: str) -> str | None:
        return os.getenv(f"TUTOR_EFFORT_{stage.upper()}") or None

    def api_key(self, name: str) -> str | None:
        return os.getenv(name) or None

    def startup_problems(self) -> list[str]:
        """Settings the server cannot serve students with, one message each. In production any of them refuses the
        start; locally only a missing API key is checked, and it is a warning."""
        variable = api_key_variable(self)
        problems = [] if self.api_key(variable) else [f"{variable} is not set (LLM_PROVIDER={self.LLM_PROVIDER})"]
        if self.LLM_PROVIDER == "litellm" and not self.LITELLM_BASE_URL:
            problems.append("LITELLM_BASE_URL is not set (LLM_PROVIDER=litellm)")
        if self.LLM_PROVIDER == "lamb":
            settings = {"LAMB_BASE_URL": self.LAMB_BASE_URL, "LAMB_ASSISTANTS": self.LAMB_ASSISTANTS}
            problems += [f"{name} is not set (LLM_PROVIDER=lamb)" for name, value in settings.items() if not value]
        launch = {
            "LTI_CONSUMER_KEY": self.LTI_CONSUMER_KEY,
            "LTI_SECRET": self.LTI_SECRET,
            "PUBLIC_BASE_URL": self.PUBLIC_BASE_URL,
        }
        missing = [name for name, value in launch.items() if not value]
        if 0 < len(missing) < len(launch):
            problems.append(f"{', '.join(missing)} not set: LTI launches need {', '.join(launch)}")
        if self.PUBLIC_BASE_URL and urlsplit(self.PUBLIC_BASE_URL).path:
            problems.append("PUBLIC_BASE_URL must have no path: the pages are served from the root of the address")
        if self.DEMO_REQUESTED and not self.DEMO_MODE and not self.PRODUCTION:
            problems.append(
                "TUTOR_DEMO=1 is ignored: with LTI launches it would make every student whoever runs the tool"
            )
        if self.ACCESS_POLICY == "lti" and not self.launch_url and not 0 < len(missing) < len(launch):
            problems.append(f"TUTOR_ACCES=lti lets nobody in without LTI launches: set {', '.join(launch)}")
        if not self.PRODUCTION:
            return problems
        if self.launch_url and not self.launch_url.startswith("https://"):
            problems.append("PUBLIC_BASE_URL must be https: a launch answers with the student's access token")
        if not os.getenv("DATABASE_URL"):
            problems.append(
                "DATABASE_URL is not set: in production say where the data lives, on a disk that outlives the container"
            )
        if not self.PROFESSOR_KEY:
            problems.append("TUTOR_CLAU_PROFESSOR is not set: nobody could see solutions or open the professor panel")
        if self.DEMO_REQUESTED:
            problems.append("TUTOR_DEMO=1 is for local use only: it publishes the API schema and the model setup")
        return problems

    @property
    def lti_secrets(self) -> list[str]:
        return [secret for secret in (self.LTI_SECRET, self.LTI_PREVIOUS_SECRET) if secret]

    @property
    def launch_url(self) -> str | None:
        """Where a learning platform sends its LTI launches, exactly as it signs it; None when they are off."""
        if not (self.LTI_CONSUMER_KEY and self.LTI_SECRET and self.PUBLIC_BASE_URL):
            return None
        return f"{self.PUBLIC_BASE_URL}/lti/launch"

    @property
    def async_database_url(self) -> str:
        return async_url(self.DATABASE_URL)


def _daily_limit(name: str) -> int | None:
    raw = os.getenv(name)
    if not raw:
        return None
    if not raw.isdecimal() or int(raw) < 1:
        raise ValueError(f"{name}={raw!r}: must be a whole number from 1, or unset for no limit")
    return int(raw)


def async_url(url: str) -> str:
    """The same database with an async driver: psycopg serves both modes, plain SQLite gets aiosqlite."""
    if url.startswith("sqlite:///"):
        return "sqlite+aiosqlite:///" + url.removeprefix("sqlite:///")
    if url.startswith("postgresql://") or url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.split("://", 1)[1]
    return url


def api_key_variable(config: Config) -> str:
    """The environment variable that holds the configured provider's API key."""
    return API_KEY_VARIABLES[config.LLM_PROVIDER]
