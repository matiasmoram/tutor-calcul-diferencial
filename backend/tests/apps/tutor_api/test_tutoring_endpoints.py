import base64
import json
from functools import partial

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api.schemas.tutoring import ProgressResponse
from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import SessionId
from core.shared.llm.client import LLMError, Stage
from core.tutoring.application.turn_handler import TURN_CLAIM_TIMEOUT_S
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.infra.sqlmodel_repository import SQLModelTutorSessionRepository
from tests.core.tutoring.builders import OK, diagnosis_json
from tests.fakes.llm import ScriptedLLMClient
from tests.fixtures.course import authored_course


def _start(api: TestClient, exercise: str = "t2-4c") -> str:
    return api.post("/api/sessions", json={"exercici_id": exercise}).json()["session_id"]


def test_a_session_shows_background_theory_and_the_outline_only_to_professors(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = api.post("/api/sessions", json={"exercici_id": "t2-4c"}).json()
    assert out["exercici"]["id"] == "t2-4c" and out["llista"]["id"] == "tema-2" and out["passos"]
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "k")
    api.app.state.tutor.config.__init__()
    student = api.post("/api/sessions", json={"exercici_id": "t2-4c"}).json()
    assert "passos" not in student and "resultat" not in student and "teoria" in student
    assert api.post("/api/sessions", json={"exercici_id": "t9-9"}).status_code == 404
    malformed = api.post("/api/sessions", json={"exercici_id": "../x"})
    assert malformed.status_code == 404 and malformed.json()["detail"] == "Exercici desconegut"


def test_a_turn_is_stored_and_logged_and_students_get_no_trace(
    api: TestClient, scripted_llm: ScriptedLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sid = _start(api)
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json(), diagnosis_json())
    scripted_llm.then(Stage.REPLY, {"text": "Què has provat fins ara?"}, {"text": "I amb rectes, què obtens?"})
    scripted_llm.then(Stage.GUARD, OK, OK)
    professor = api.post(f"/api/sessions/{sid}/missatges", json={"text": "no sé per on començar"}).json()
    assert professor["missatge"] == "Què has provat fins ara?" and professor["trace"]["torn"] == 1
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "k")
    api.app.state.tutor.config.__init__()
    student = api.post(f"/api/sessions/{sid}/missatges", json={"text": "res"}).json()
    assert student["trace"] == {"fallback": False}
    turns = api.get(f"/api/professor/sessions/{sid}", headers={"X-Clau-Professor": "k"}).json()
    assert [t["alumne"] for t in turns] == ["no sé per on començar", "res"] and turns[0]["exercici"] == "t2-4c"
    [summary] = api.get("/api/professor/sessions", headers={"X-Clau-Professor": "k"}).json()
    assert summary["torns"] == 2
    assert api.get("/api/professor/sessions").status_code == 403


def test_a_reloaded_page_finds_the_conversation_and_nothing_more(
    api: TestClient, scripted_llm: ScriptedLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TUTOR_CLAU_PROFESSOR", "k")
    api.app.state.tutor.config.__init__()
    opened = api.post("/api/sessions", json={"exercici_id": "t2-4c"}).json()
    done, *pending = authored_course().exercise("t2-4c").steps
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json(steps={done.id: "completat"}, nivell_desorientacio="en_cami"))
    scripted_llm.then(Stage.REPLY, {"text": "Bé. Mira la Proposició 10 del Tema 2: i ara?"}).then(Stage.GUARD, OK)
    url = f"/api/sessions/{opened['session_id']}"
    answer = api.post(f"{url}/missatges", json={"text": "per les rectes surt 0"}).json()
    progress = {
        "fets": [done.title],
        "total": 1 + len(pending),
        "tancat": False,
        "teoria": [],
        "repassa": [],
        "seguir": None,
    }
    assert answer["progres"] == progress
    resumed = api.get(url).json()
    past = {"alumne": "per les rectes surt 0"} | {k: answer[k] for k in ("missatge", "referencies", "trace")}
    assert resumed == {"sessio": opened | {"progres": progress}, "torns": [past], "en_curs": False}
    assert past["trace"] == {"fallback": False}
    text = api.get(url).text
    assert not any(json.dumps(secret)[1:-1] in text for s in pending for secret in (s.title, s.idea, s.detail))


def test_the_theory_of_the_steps_is_named_only_once_the_exercise_is_closed() -> None:
    exercise = authored_course().exercise("t2-4c")
    theory = [r.item_id for s in exercise.steps for r in s.theory]
    open_, closed = (
        ProgressResponse.of(exercise, SessionState(completed=exercise.step_ids, closed=c)) for c in (False, True)
    )
    assert open_.teoria == [] and closed.teoria == list(dict.fromkeys(theory)) and theory


def test_a_closed_exercise_says_what_its_solution_rests_on_also_after_a_reload(
    api: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    url = f"/api/sessions/{_start(api)}"
    assert api.get(url).json()["sessio"]["progres"]["teoria"] == []
    solved = diagnosis_json(
        steps=dict.fromkeys(authored_course().exercise("t2-4c").step_ids, "completat"),
        resultat_proposat="correcte",
        resultat_justificat=True,
    )
    scripted_llm.then(Stage.DIAGNOSIS, solved).then(Stage.REPLY, {"text": "Molt bé, ja ho tens!"}).then(Stage.GUARD, OK)
    progress = api.post(f"{url}/missatges", json={"text": "ho acoto per |x| i dona 0"}).json()["progres"]
    assert progress["tancat"] and progress["teoria"]
    assert api.get(url).json()["sessio"]["progres"] == progress
    assert api.get(f"/api/sessions/{_start(api)}").json()["sessio"]["progres"]["teoria"] == []


def test_what_the_mistakes_broke_and_where_to_go_next_wait_for_the_end(
    api: TestClient, scripted_llm: ScriptedLLMClient
) -> None:
    steps = authored_course().exercise("t5-11").step_ids
    url = f"/api/sessions/{_start(api, 't5-11')}"
    wrong = diagnosis_json("t5-11", errors_detectats=["oblida_punt_critic"], nivell_desorientacio="en_cami")
    solved = diagnosis_json(
        "t5-11", dict.fromkeys(steps, "completat"), resultat_proposat="correcte", resultat_justificat=True
    )
    for diagnosed in (wrong, *[solved] * len(steps)):  # a step is accepted per message
        scripted_llm.then(Stage.DIAGNOSIS, diagnosed).then(Stage.REPLY, {"text": "Mira-ho bé."}).then(Stage.GUARD, OK)
    open_ = api.post(f"{url}/missatges", json={"text": "la hessiana és definida, és un mínim"}).json()["progres"]
    assert not open_["tancat"] and open_["repassa"] == [] and open_["seguir"] is None
    for _ in steps:
        closed = api.post(f"{url}/missatges", json={"text": "és crític, però la hessiana és indefinida"}).json()[
            "progres"
        ]
    assert closed["tancat"]
    [broken] = closed["repassa"]
    assert broken["id"] == "T5.33" and broken["pregunta"].startswith("El criteri de la hessiana té una hipòtesi")
    assert {"activitat": "afirmacions", "id": "T5.33"}.items() <= closed["seguir"]["passos"][0].items()
    assert api.get(url).json()["sessio"]["progres"] == closed


def test_a_page_reloaded_during_a_turn_knows_it_is_running(api: TestClient) -> None:
    sid = _start(api)
    sessions = SQLModelTutorSessionRepository(api.app.state.tutor.sessions)
    now = SystemClock().now()
    assert api.portal is not None  # the app's event loop
    assert api.portal.call(partial(sessions.claim_turn, SessionId(sid), now, stale_before=0))
    assert api.get(f"/api/sessions/{sid}").json()["en_curs"] is True
    api.portal.call(sessions.release_turn, SessionId(sid), now)
    dead = now - TURN_CLAIM_TIMEOUT_S - 1
    assert api.portal.call(partial(sessions.claim_turn, SessionId(sid), dead, stale_before=0))
    assert api.get(f"/api/sessions/{sid}").json()["en_curs"] is False  # that turn died without releasing it


def test_a_failed_diagnosis_leaves_the_session_unchanged(api: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    sid = _start(api)
    scripted_llm.then(Stage.DIAGNOSIS, LLMError("boom"))
    r = api.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"})
    assert r.status_code == 502
    assert r.json()["detail"] == "No s'ha pogut preparar la resposta. Torna-ho a provar."  # not "boom"
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json())
    scripted_llm.then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    assert api.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"}).json()["trace"]["torn"] == 1


def test_unknown_sessions(api: TestClient) -> None:
    malformed = api.post("/api/sessions/nope/missatges", json={"text": "x"})
    assert malformed.status_code == 404 and malformed.json()["detail"] == "Sessió desconeguda"
    assert api.post(f"/api/sessions/{'0' * 32}/missatges", json={"text": "x"}).status_code == 404
    assert api.get(f"/api/professor/sessions/{'0' * 32}").status_code == 404


def test_photo_transcription(api: TestClient, scripted_llm: ScriptedLLMClient) -> None:
    sid = _start(api)
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode()
    scripted_llm.then(
        Stage.TRANSCRIPTION,
        {"transcripcio": "$x^2$", "llegibilitat": "bona", "contingut": "treball_matematic", "dubtes": []},
    )
    out = api.post(f"/api/sessions/{sid}/transcripcio", json={"imatge": png}).json()
    assert out["transcripcio"] == "$x^2$" and out["crida"]["stage"] == "transcription"
    assert api.post(f"/api/sessions/{sid}/transcripcio", json={"imatge": "nope"}).status_code == 400
    gif = "data:image/gif;base64," + base64.b64encode(b"GIF").decode()
    assert api.post(f"/api/sessions/{sid}/transcripcio", json={"imatge": gif}).status_code == 400


def test_the_transcription_and_session_list_json_is_pinned(
    api: TestClient, scripted_llm: ScriptedLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SystemClock, "now", lambda _self: 1_700_000_000.0)
    sid = _start(api)
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode()
    transcription = {"transcripcio": "$x^2$", "llegibilitat": "parcial", "contingut": "treball_matematic"}
    scripted_llm.then(Stage.TRANSCRIPTION, transcription | {"dubtes": ["línia 2"]})
    assert api.post(f"/api/sessions/{sid}/transcripcio", json={"imatge": png}).text == (
        '{"transcripcio":"$x^2$","llegibilitat":"parcial","contingut":"treball_matematic","dubtes":["línia 2"],'
        '"crida":{"stage":"transcription","model":"scripted","latency_ms":1,"input_tokens":10,"output_tokens":2,'
        '"cached_tokens":0}}'
    )
    scripted_llm.then(Stage.DIAGNOSIS, diagnosis_json())
    scripted_llm.then(Stage.REPLY, {"text": "Què has provat?"})
    scripted_llm.then(Stage.GUARD, OK)
    api.post(f"/api/sessions/{sid}/missatges", json={"text": "hola"})
    assert api.get("/api/professor/sessions").text == (
        f'[{{"id":"{sid}","exercici":"t2-4c","alumne":null,"inici":1700000000.0,"darrer":1700000000.0,"torns":1,'
        '"tancat":false,"fallbacks":0,"rebutjos_guardia":0,"bucles":0,"mostrar_pas":0,"frustracio":0}]'
    )
