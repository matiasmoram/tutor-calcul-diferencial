import json

import pytest
from fastapi.testclient import TestClient

from apps.tutor_api.rate_limiter import RateLimiter
from apps.tutor_api.schemas.proofs import MAX_LINES
from apps.tutor_api.server import create_app
from core.proofs.domain.entities.proof import Proof, ProofCatalog
from core.proofs.domain.exceptions import InvalidOrderException, InvalidProofContentException
from core.proofs.infra.yaml_proof_source import YamlProofSource
from tests.fakes.llm import ScriptedLLMClient
from tests.fixtures.proofs import authored_proof, authored_proofs

PROOF = authored_proof("extrem-condicionat")
URL = f"/api/ordena/{PROOF.id}"


def _keys(proof: Proof, *ids: str) -> list[str]:
    keys = {line.id: key for key, line in proof.shuffled.items()}
    return [keys[i] for i in ids]


RIGHT = _keys(PROOF, *(line.id for line in PROOF.lines))


def test_the_list_says_what_each_proof_is_and_where_the_notes_have_it(api: TestClient) -> None:
    proofs = api.get("/api/ordena").json()
    assert [p["id"] for p in proofs] == list(authored_proofs().proofs)
    listed = next(p for p in proofs if p["id"] == PROOF.id)
    assert listed["linies_bones"] == 7 and listed["apunts"]["pdf"].endswith("#page=12")
    assert "demostracio" not in listed["apunts"]


def test_a_proof_shows_every_line_and_nothing_about_them(api: TestClient) -> None:
    for proof in authored_proofs().proofs.values():
        body = api.get(f"/api/ordena/{proof.id}").json()
        assert set(body) == {"id", "titol", "linies_bones", "apunts", "enunciat", "avis", "linies"}
        assert all(set(line) == {"id", "text"} for line in body["linies"])
        assert sorted(line["text"] for line in body["linies"]) == sorted(line.text for line in proof.shown)
        assert [line["id"] for line in body["linies"]] == sorted(line["id"] for line in body["linies"])
        sent = json.dumps(body, ensure_ascii=False)
        secrets = [w.question for w in proof.wrong] + [q.help for q in proof.questions]
        assert not [s for s in secrets if json.dumps(s, ensure_ascii=False)[1:-1] in sent]


def test_a_complete_proof_brings_the_questions_without_their_answers(api: TestClient) -> None:
    body = api.post(f"{URL}/comprova", json={"ordre": RIGHT}).json()
    assert (body["resultat"], body["posicio"], body["avis"]) == ("completa", None, "")
    assert body["seguir"]["passos"][0] | {"titol": ""} == {
        "activitat": "errades",
        "id": "T6.13",
        "motiu": "mateix_resultat",
        "resultat": "T6.13",
        "titol": "",
    }
    assert len(body["preguntes"]) == 2 and all(set(q) == {"text", "opcions"} for q in body["preguntes"])


def test_the_first_line_that_fails_is_explained(api: TestClient) -> None:
    gap = api.post(f"{URL}/comprova", json={"ordre": _keys(PROOF, "v", "extrem")}).json()
    assert (gap["resultat"], gap["posicio"], gap["preguntes"], gap["seguir"]) == ("salt", 1, [], None)
    assert gap["avis"] == "Aquesta línia fa servir això, que encara no tens: la corba $\\alpha$. D'on surt?"
    wrong = api.post(f"{URL}/comprova", json={"ordre": _keys(PROOF, "lliure")}).json()
    assert (wrong["resultat"], wrong["posicio"]) == ("falsa", 0) and wrong["avis"].endswith("?")
    beginning = api.post(f"{URL}/comprova", json={"ordre": RIGHT[:3]}).json()
    assert (beginning["resultat"], beginning["posicio"], beginning["preguntes"]) == ("incompleta", None, [])


def test_the_answers_are_marked_on_the_server(api: TestClient) -> None:
    question = PROOF.questions[0]
    right = api.post(f"{URL}/preguntes/0", json={"opcio": question.right}).json()
    assert right == {"correcta": True, "ajuda": ""}
    wrong = api.post(f"{URL}/preguntes/0", json={"opcio": question.right + 1}).json()
    assert wrong == {"correcta": False, "ajuda": question.help}


def test_what_does_not_exist_is_a_404(api: TestClient) -> None:
    for path in ("/api/ordena/cap", "/api/ordena/NO%20VAL"):
        assert api.get(path).status_code == 404
        assert api.post(f"{path}/comprova", json={"ordre": RIGHT}).status_code == 404
    for number in (2, -1):
        assert api.post(f"{URL}/preguntes/{number}", json={"opcio": 0}).status_code == 404


@pytest.mark.parametrize("order", [[], ["x"], ["\ud800"], RIGHT[:1] * 2, ["0" * 12]], ids=repr)
def test_an_order_that_cannot_be_one_is_a_422(api: TestClient, order: list[str]) -> None:
    r = api.post(f"{URL}/comprova", content=json.dumps({"ordre": order}), headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_an_order_longer_than_any_proof_is_refused_for_its_length(api: TestClient) -> None:
    def refused_as(length: int) -> object:
        detail = api.post(f"{URL}/comprova", json={"ordre": [f"{i:012x}" for i in range(length)]}).json()["detail"]
        return [e["type"] for e in detail] if isinstance(detail, list) else detail

    assert refused_as(MAX_LINES + 1) == ["too_long"]
    assert refused_as(MAX_LINES) == InvalidOrderException().message


@pytest.mark.parametrize(
    ("broken", "named"),
    [
        (PROOF.model_copy(update={"theory": "T6.99"}), r"T6\.99"),
        (PROOF.model_copy(update={"wrong": [PROOF.wrong[0].model_copy(update={"misconception": "cap"})]}), "cap"),
    ],
    ids=["item of the notes", "misconception"],
)
def test_the_server_does_not_start_with_an_unknown_reference(
    ready_to_start: None, monkeypatch: pytest.MonkeyPatch, broken: Proof, named: str
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(YamlProofSource, "load", lambda self: ProofCatalog(proofs={broken.id: broken}))
    app = create_app(llm=ScriptedLLMClient({}))
    with pytest.raises(InvalidProofContentException, match=f"desconegu.*: {named}$"), TestClient(app):
        pass


def test_the_checks_are_rate_limited(api: TestClient) -> None:
    api.app.state.tutor.limiter = RateLimiter(per_minute=2)
    assert api.post(f"{URL}/comprova", json={"ordre": RIGHT}).status_code == 200
    assert api.post(f"{URL}/preguntes/0", json={"opcio": 0}).status_code == 200
    assert api.post(f"{URL}/comprova", json={"ordre": RIGHT}).status_code == 429
    assert api.post(f"{URL}/preguntes/0", json={"opcio": 0}).status_code == 429


def test_no_proof_is_longer_than_an_order_can_be() -> None:
    assert max(len(p.shown) for p in authored_proofs().proofs.values()) <= MAX_LINES
