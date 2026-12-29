"""The per-parts ("Pas a pas") HTTP contract read by frontend/errades.js."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api import server
from core.mistakes.domain.entities.parted_mistake_exercise import MistakeDocument, PartedMistakeExercise
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.sqlmodel_repository import SQLModelMistakeExerciseRepository
from core.shared.llm.client import JsonObject, LLMError, Stage
from core.shared.storage.session_provider import SQLModelSessionProvider
from tests.core.mistakes.builders import PARTS, parted, solution, theory_parted
from tests.fakes.llm import ScriptedLLMClient

DOC = parted()  # t2-4c, normal: part 1 clean, parts 2 and 3 with one error each ("pista 2", "pista 3")
THEORY_DOC = PartedMistakeExercise.model_validate(
    theory_parted().model_dump(mode="json") | {"id": "0000000000cc", "exercici": "T3.13"}
)
START = {"exercici_id": "t2-4c", "dificultat": "normal", "format": "per_parts"}
HINT = "Què compares en el que has marcat, i com sabries quin costat és més gran?"
GRADING_KEYS = {"nota", "trobats", "total", "falsos_positius", "anotacions", "errors", "resum", "crida"}


@pytest.fixture
def ready_to_start(ready_to_start: None, tmp_path: Path) -> None:
    """Without the repository's own per-parts documents: here a session opens the one the test stores."""
    with closing(sqlite3.connect(tmp_path / "api.db")) as db, db:
        db.execute("DELETE FROM mistake_exercises WHERE layout = 'per_parts'")


def _store(api: TestClient, *documents: MistakeDocument) -> None:
    """Into the running app's database, on its event loop."""
    repository = SQLModelMistakeExerciseRepository(api.app.state.tutor.sessions)
    assert api.portal is not None
    for document in documents:
        api.portal.call(repository.save, document)


def _start(api: TestClient, body: JsonObject = START) -> str:
    out = api.post("/api/errades/sessions", json=body)
    assert out.status_code == 200, out.text
    return out.json()["session_id"]


def _on(k: int) -> JsonObject:
    """An annotation on the quote of the document's k-th error (document-wide fragment numbers)."""
    m = DOC.mistakes[k]
    return {"id": f"meva-{k}", "fragment": m.fragment, "inici": m.start, "fi": m.end, "comentari": "està girada"}


def _found(mistake: str) -> JsonObject:
    """The grader's answer: the first annotation finds `mistake` and explains it."""
    return {
        "avaluacions": [{"anotacio": "a1", "error": mistake, "explicacio": "correcta", "feedback": "Bé."}],
        "resum": "Molt bé.",
    }


def _strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def test_a_per_parts_session_shows_the_titles_and_the_first_flawed_part_only(api: TestClient) -> None:
    _store(api, DOC)
    out = api.post("/api/errades/sessions", json=START).json()
    assert out["generada_ara"] is False and out["font"] == "problema" and out["exercici"]["id"] == "t2-4c"
    assert out["solucio"] == {
        "id": DOC.id,
        "font": "problema",
        "dificultat": "normal",
        "format": "per_parts",
        "n_enunciat": 0,
        "n_errors": 2,
        "parts": [
            {"part": 1, "titol": DOC.parts[0].title, "revisar": False},
            {"part": 2, "titol": DOC.parts[1].title, "revisar": True},
            {"part": 3, "titol": DOC.parts[2].title, "revisar": True},
        ],
        "actual": {
            "part": 2,
            "primer_fragment": 3,
            "fragments": DOC.parts[1].flawed_fragments,
            "anteriors": [{"part": 1, "fragments": PARTS[0][1]}],
        },
    }
    # Never the errors, the correct text of the part under review, nor anything of the parts after it.
    shown = "\n".join(_strings(out))
    clean_of_flawed = PARTS[1][1][0]
    assert clean_of_flawed not in DOC.parts[1].flawed_fragments  # the fragment the error changed
    hidden = [clean_of_flawed, *PARTS[2][1], *(DOC.parts[2].flawed_fragments or []), "pista 2", "pista 3"]
    assert not [h for h in hidden if h in shown]


def test_the_layout_is_validated_and_the_whole_document_is_the_default(api: TestClient) -> None:
    _store(api, DOC)
    assert api.post("/api/errades/sessions", json=START | {"format": "tot"}).status_code == 422
    whole = api.post("/api/errades/sessions", json={"exercici_id": "t1-10b"}).json()["solucio"]
    assert set(whole) == {"id", "font", "dificultat", "fragments", "n_enunciat", "n_errors"}


def test_parts_are_graded_in_order_up_to_the_final_result(api: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    _store(api, DOC)
    scripted_llm.then(Stage.MISTAKES_GRADING, _found("e1"))
    sid = _start(api)
    url = f"/api/errades/sessions/{sid}/parts"
    early = api.post(f"{url}/3/correccio", json={"anotacions": []})
    assert early.status_code == 409 and early.json()["detail"] == "Primer cal corregir la part anterior."
    for clean_or_missing in (1, 4):
        assert api.post(f"{url}/{clean_or_missing}/correccio", json={"anotacions": []}).status_code == 404

    first = api.post(f"{url}/2/correccio", json={"anotacions": [_on(0)]}).json()
    assert set(first) == GRADING_KEYS | {"part", "correcte", "teoria", "seguent", "final"}
    assert first["part"] == 2 and first["nota"] == 100 and first["trobats"] == 1 and first["total"] == 1
    assert first["errors"] == [DOC.mistakes[0].model_dump(mode="json")]
    assert first["anotacions"] == [
        {
            "id": "meva-0",
            "error": "e1",
            "localitzacio": "exacta",
            "explicacio": "correcta",
            "feedback": "Bé.",
            "punts": 1.0,
        }
    ]
    assert first["resum"] == "Molt bé." and first["crida"]["model"] == "scripted"
    assert first["correcte"] == PARTS[1][1]
    assert first["seguent"] == {
        "part": 3,
        "primer_fragment": 5,
        "fragments": DOC.parts[2].flawed_fragments,
        "anteriors": [],
    }
    assert first["final"] is None  # and with it where to go next: the solution has not been read whole
    assert (
        "seguir" not in json.dumps(first) and first["teoria"] == []
    )  # a slip with an inequality: no theory explains it

    # "No el trobo": nothing marked, no model call, 0 for the part, and the session's result.
    last = api.post(f"{url}/3/correccio", json={"anotacions": []}).json()
    assert last["nota"] == 0 and last["errors"] == [DOC.mistakes[1].model_dump(mode="json")]
    assert last["seguent"] is None and scripted_llm.calls(Stage.MISTAKES_GRADING) == 1
    onward = last["final"].pop("seguir")
    assert onward["passos"][0] == {
        "activitat": "exercicis",
        "id": "t2-4c",
        "motiu": "fes_lo",
        "resultat": None,
        "titol": "",
    }
    assert last["final"] == {
        "nota": 50,
        "trobats": 1,
        "total": 2,
        "falsos_positius": 0,
        "parts": [{"part": 2, "nota": 100, "pista": False}, {"part": 3, "nota": 0, "pista": False}],
        "resolucio": [{"part": i, "fragments": fragments} for i, (_, fragments) in enumerate(PARTS, 1)],
    }

    # A graded part is graded once: a resubmission gets the stored result.
    again = api.post(f"{url}/2/correccio", json={"anotacions": []}).json()
    assert again | {"final": None, "seguent": first["seguent"]} == first and again["final"] == last["final"] | {
        "seguir": onward
    }
    assert again["seguent"] is None
    assert scripted_llm.calls(Stage.MISTAKES_GRADING) == 1


def test_a_hint_answers_the_work_sent_and_costs_its_part_once(api: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    _store(api, DOC)
    down = LLMError("down")
    scripted_llm.then(Stage.MISTAKES_HINT, down, {"lectura": "No en diu res.", "delaten": ["signe"], "pista": HINT})
    scripted_llm.then(Stage.MISTAKES_GRADING, _found("e1"))
    sid = _start(api)
    url = f"/api/errades/sessions/{sid}/parts"
    later = api.post(f"{url}/3/pista")
    assert later.status_code == 409 and later.json()["detail"] == "Primer cal corregir la part anterior."
    assert api.post(f"{url}/1/pista").status_code == 404
    assert api.post(f"{url}/2/pista", json={"missatge": "x" * 501}).status_code == 422
    # Nothing marked nor written, not even a body, and the model down: the stored hint.
    stored = {"missatge": "", "pista": "pista 2"}
    assert api.post(f"{url}/2/pista").json() == {"pistes": [stored], "pista": "pista 2"}
    work = {"anotacions": [_on(0)], "missatge": "no sé per què"}
    assert api.post(f"{url}/2/pista", json=work).json() == {
        "pistes": [stored, {"missatge": "no sé per què", "pista": HINT}],
        "pista": HINT,
    }
    assert '"no sé per què"' in scripted_llm.requests[Stage.MISTAKES_HINT][1].user

    graded = api.post(f"{url}/2/correccio", json={"anotacions": [_on(0)]}).json()
    assert graded["nota"] == 85
    last = api.post(f"{url}/3/correccio", json={"anotacions": []}).json()
    assert last["final"]["nota"] == 42
    assert last["final"]["parts"] == [{"part": 2, "nota": 85, "pista": True}, {"part": 3, "nota": 0, "pista": False}]


def test_without_the_table_of_the_hints_the_server_starts_and_gives_the_stored_one(
    ready_to_start: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The code may be deployed before its Postgres migration is applied by hand."""
    with closing(sqlite3.connect(tmp_path / "api.db")) as db, db:
        db.execute("DROP TABLE mistake_asked_hints")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("TUTOR_DEMO", "1")
    llm = ScriptedLLMClient({})
    with TestClient(server.create_app(llm=llm)) as api:
        _store(api, DOC)
        url = f"/api/errades/sessions/{_start(api)}"
        stored = [{"missatge": "", "pista": "pista 2"}]
        assert api.post(f"{url}/parts/2/pista", json={"anotacions": [_on(0)]}).json()["pistes"] == stored
        again = api.post(f"{url}/parts/2/pista", json={"anotacions": [_on(0)]})
        assert again.status_code == 409 and llm.calls(Stage.MISTAKES_HINT) == 0
        resumed = api.get(url).json()
        assert resumed["pistes"] == {"2": stored} and resumed["pistes_per_part"] == 1
        assert api.post(f"{url}/parts/2/correccio", json={"anotacions": []}).status_code == 200
        [exported] = api.get("/api/professor/exportacio/errades").json()["sessions"]
        assert exported["pistes"] == [2] and exported["pistes_donades"] == []


def test_a_session_is_read_back_part_by_part_as_it_was_corrected(
    api: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    _store(api, DOC)
    scripted_llm.then(Stage.MISTAKES_GRADING, _found("e1"))
    started = api.post("/api/errades/sessions", json=START).json()
    url = f"/api/errades/sessions/{started['session_id']}"
    assert started["pistes_per_part"] == 3
    opened = {key: started[key] for key in ("session_id", "solucio", "pistes_per_part")}
    opened |= {"anotacions": [], "resultat": None}
    assert api.get(url).json() == opened | {"parts": [], "pistes": {}}

    api.post(f"{url}/parts/2/pista", json={"missatge": "no ho veig"})
    hinted = {"pistes": {"2": [{"missatge": "no ho veig", "pista": "pista 2"}]}}
    [exported] = api.get("/api/professor/exportacio/errades").json()["sessions"]
    [given] = exported["pistes_donades"]
    assert given.pop("t") > 0
    assert given == {"part": 2, "anotacions": [], "missatge": "no ho veig", "pista": "pista 2", "viva": False}
    assert api.get(url).json() == opened | {"parts": []} | hinted
    first = {
        "anotacions": [_on(0)],
        "resultat": api.post(f"{url}/parts/2/correccio", json={"anotacions": [_on(0)]}).json(),
    }
    halfway = api.get(url).json()
    assert halfway == opened | {"parts": [first]} | hinted
    # Still nothing that would give away the part under review.
    shown = "\n".join(_strings(halfway))
    assert "pista 3" not in shown
    assert not [f for f in PARTS[2][1] if f not in (DOC.parts[2].flawed_fragments or []) and f in shown]

    # The first part comes back as it was when it was graded: with the part after it, not with the final result.
    last = {"anotacions": [], "resultat": api.post(f"{url}/parts/3/correccio", json={"anotacions": []}).json()}
    assert api.get(url).json() == opened | {"parts": [first, last]} | hinted
    assert scripted_llm.calls(Stage.MISTAKES_GRADING) == 1


def test_each_layout_answers_only_on_its_own_endpoints(api: TestClient) -> None:
    _store(api, DOC)
    parts_sid = _start(api)
    r = api.post(f"/api/errades/sessions/{parts_sid}/correccio", json={"anotacions": []})
    assert r.status_code == 409 and r.json()["detail"] == "Aquest document es corregeix part per part."
    whole_sid = _start(api, {"exercici_id": "t1-10b"})
    for path in ("pista", "correccio"):
        r = api.post(f"/api/errades/sessions/{whole_sid}/parts/1/{path}", json={"anotacions": []})
        assert r.status_code == 409 and r.json()["detail"] == "Aquest document es corregeix sencer, no per parts."
    for unknown in ("nope", "0" * 32):
        for path in ("pista", "correccio"):
            r = api.post(f"/api/errades/sessions/{unknown}/parts/2/{path}", json={"anotacions": []})
            assert r.status_code == 404


def test_a_theory_session_reveals_the_notes_only_with_the_final_result(api: TestClient) -> None:
    _store(api, THEORY_DOC)
    out = api.post("/api/errades/sessions", json={"teoria_id": "T3.13", "format": "per_parts"}).json()
    assert out["teoria"]["id"] == "T3.13" and "exercici" not in out
    assert out["solucio"]["font"] == "teoria" and out["solucio"]["n_enunciat"] == 2
    url = f"/api/errades/sessions/{out['session_id']}/parts"
    first = api.post(f"{url}/1/correccio", json={"anotacions": []}).json()
    assert "original" not in first and first["final"] is None
    last = api.post(f"{url}/3/correccio", json={"anotacions": []}).json()
    assert "original" not in last and last["final"]["original"]["id"] == "T3.13"


def test_availability_is_listed_by_layout(api: TestClient) -> None:
    _store(api, DOC, THEORY_DOC)
    whole = api.get("/api/errades/disponibles").json()
    assert whole and api.get("/api/errades/disponibles?format=sencer").json() == whole
    ready = {"t2-4c": {"normal": 1}, "T3.13": {"normal": 1}}
    assert api.get("/api/errades/disponibles?format=per_parts").json() == ready
    assert api.get("/api/errades/disponibles?format=tot").status_code == 422

    def theory(query: str) -> dict[str, dict[str, int]]:
        temes = api.get(f"/api/errades/teoria{query}").json()["temes"]
        return {i["id"]: i["disponibles"] for t in temes for i in t["items"] if i["disponibles"]}

    assert theory("?format=per_parts") == {"T3.13": {"normal": 1}}
    assert theory("") == theory("?format=sencer") and theory("")["T2.12"]
    assert api.get("/api/errades/teoria?format=tot").status_code == 422


async def test_seeding_imports_the_missing_documents_of_both_layouts(
    session_provider: SQLModelSessionProvider, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mistakes = SQLModelMistakeExerciseRepository(session_provider)
    edited = THEORY_DOC.model_copy(update={"created_at": 2.0})
    await mistakes.save(edited)  # already stored: its file does not overwrite it
    files = JsonFileMistakeSource(tmp_path / "generats" / "errades")
    for document in (DOC, THEORY_DOC, solution()):
        files.save(document)
    monkeypatch.setattr(server, "BACKEND_DIR", tmp_path)
    await server._seed_generated(session_provider)
    assert [d.id for d in await mistakes.of_source("t2-4c", "normal", "per_parts")] == [DOC.id]
    assert [d.id for d in await mistakes.of_source("t2-4c", "normal")] == [solution().id]
    assert await mistakes.get(THEORY_DOC.id) == edited
