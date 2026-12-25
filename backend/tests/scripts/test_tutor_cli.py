"""scripts/tutor_cli.py against the real API: what a professor downloads, and what the program refuses to do."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api.server import create_app
from tests.apps.tutor_api.launches import accept_launches, entered
from tests.fakes.llm import ScriptedLLMClient
from tests.scripts.loader import load_script

tutor_cli = load_script("tutor_cli")


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'api.db').as_posix()}")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    for name in ("RENDER", "TUTOR_DEMO", "TUTOR_CLAU_PROFESSOR"):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(llm=ScriptedLLMClient({}))) as client:
        yield accept_launches(client, monkeypatch)


def _over(api: TestClient) -> Callable[[str, dict[str, str]], tuple[int, bytes]]:
    """The network: the program's requests answered by the real app."""

    def fetch(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
        response = api.get(url.removeprefix("https://tutor.example.edu"), headers=headers)
        return response.status_code, response.content

    return fetch


def _key(api: TestClient) -> str:
    professor = entered(api, user_id="prof", roles="Instructor")
    return api.post("/api/professor/clau", headers=professor).json()["clau"]


def _client(api: TestClient, key: str) -> object:
    return tutor_cli.Client("https://tutor.example.edu/", key, fetch=_over(api))


def _start(api: TestClient, headers: dict[str, str]) -> str:
    return api.post("/api/sessions", json={"exercici_id": "t2-4c"}, headers=headers).json()["session_id"]


def _lines(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_each_mode_is_downloaded_to_its_own_file_page_by_page(
    api: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tutor_cli, "PAGE", 2)
    student = entered(api)
    ids = {_start(api, student) for _ in range(5)}
    _start(api, entered(api, resource_link_id="another activity"))
    counts = tutor_cli.download(_client(api, _key(api)), tmp_path / "dades", tutor_cli.MODES, None, None)
    assert counts == {"tutor": 5, "errades": 0, "afirmacions": 0}
    found = [s["sessio"] for s in _lines(tmp_path / "dades" / "tutor.jsonl")]
    assert len(found) == 5 and set(found) == ids
    assert _lines(tmp_path / "dades" / "errades.jsonl") == []


def test_a_period_is_sent_with_the_local_time_zone(api: TestClient, tmp_path: Path) -> None:
    _start(api, entered(api))
    client = _client(api, _key(api))
    since, until = tutor_cli.day("2020-01-01"), tutor_cli.day("2020-01-02")
    assert since.tzinfo is not None
    assert tutor_cli.download(client, tmp_path, ["tutor"], since, until) == {"tutor": 0}
    assert tutor_cli.download(client, tmp_path, ["tutor"], since, None) == {"tutor": 1}


def test_a_failure_leaves_the_previous_download_as_it_was(api: TestClient, tmp_path: Path) -> None:
    _start(api, entered(api))
    folder = tmp_path / "dades"
    tutor_cli.download(_client(api, _key(api)), folder, ["tutor"], None, None)
    before = (folder / "tutor.jsonl").read_bytes()
    with pytest.raises(tutor_cli.TutorError, match="clau"):
        tutor_cli.download(_client(api, "exp." + "A" * 43), folder, ["tutor"], None, None)
    assert [f.name for f in folder.iterdir()] == ["tutor.jsonl"] and (folder / "tutor.jsonl").read_bytes() == before


@pytest.mark.parametrize("url", ["http://tutor.example.edu", "ftp://tutor.example.edu", "tutor.example.edu", ""])
def test_the_key_never_travels_in_clear(url: str) -> None:
    with pytest.raises(tutor_cli.TutorError, match="https"):
        tutor_cli.Client(url, "exp.x", fetch=lambda *_: (200, b"{}"))


def test_a_local_server_needs_no_https() -> None:
    assert tutor_cli.Client("http://127.0.0.1:8000", "exp.x", fetch=lambda *_: (200, b"{}"))


@pytest.mark.parametrize("missing", ["TUTOR_URL", "TUTOR_CLAU"])
def test_without_the_address_or_the_key_it_says_which(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    monkeypatch.setenv("TUTOR_URL", "https://tutor.example.edu")
    monkeypatch.setenv("TUTOR_CLAU", "exp.x")
    monkeypatch.delenv(missing)
    assert tutor_cli.main(["exporta"]) == 1
    assert missing in capsys.readouterr().err


def test_a_day_that_is_no_day_is_refused() -> None:
    for raw in ("ahir", "2026-13-01", "01/12/2026"):
        with pytest.raises(ValueError):
            tutor_cli.day(raw)


@pytest.mark.parametrize("answer", [b"<html>", b"[]", b'{"sessions": 1}', b'{"seguent": null}'])
def test_an_answer_that_is_no_export_is_an_error(tmp_path: Path, answer: bytes) -> None:
    client = tutor_cli.Client("https://tutor.example.edu", "exp.x", fetch=lambda *_: (200, answer))
    with pytest.raises(tutor_cli.TutorError):
        tutor_cli.download(client, tmp_path, ["tutor"], None, None)
    assert not list(tmp_path.iterdir())


def test_a_busy_server_is_waited_for(tmp_path: Path) -> None:
    answers = iter([(429, b'{"detail": "Massa pagines"}'), (200, b'{"sessions": [{"sessio": "a"}], "seguent": null}')])
    waits: list[float] = []
    client = tutor_cli.Client("https://tutor.example.edu", "exp.x", fetch=lambda *_: next(answers), sleep=waits.append)
    assert tutor_cli.download(client, tmp_path, ["tutor"], None, None) == {"tutor": 1} and waits == [tutor_cli.WAIT_S]


def test_a_server_that_stays_busy_is_an_error(tmp_path: Path) -> None:
    client = tutor_cli.Client(
        "https://tutor.example.edu", "exp.x", fetch=lambda *_: (429, b"{}"), sleep=lambda _s: None
    )
    with pytest.raises(tutor_cli.TutorError, match="429"):
        tutor_cli.download(client, tmp_path, ["tutor"], None, None)


def test_the_summary_counts_students_per_misconception(tmp_path: Path) -> None:
    sessions = [
        {"sessio": "s1", "alumne": "a", "exercici": "t2-4c", "torns": [{"concepcions": ["restriccions_com_a_prova"]}]},
        {"sessio": "s2", "alumne": "a", "exercici": "t2-5a", "torns": [{"concepcions": ["restriccions_com_a_prova"]}]},
        {"sessio": "s3", "alumne": "b", "exercici": "t2-4c", "torns": [{"concepcions": ["restriccions_com_a_prova"]}]},
        {"sessio": "s4", "alumne": "b", "exercici": "t5-1a", "torns": [{"concepcions": ["polinomi_de_taylor"]}, {}]},
    ]
    path = tmp_path / "tutor.jsonl"
    path.write_text("\n".join(json.dumps(s) for s in sessions) + "\n", encoding="utf-8")
    assert tutor_cli.summary(path) == [("restriccions_com_a_prova", 2, 2), ("polinomi_de_taylor", 1, 1)]
