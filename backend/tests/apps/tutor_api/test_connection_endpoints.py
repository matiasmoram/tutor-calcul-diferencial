"""What each reply says about where to go next, and that nothing is said before time."""

import pytest
from fastapi.testclient import TestClient

from core.counterexamples.domain.entities.spec import Spec
from tests.fixtures.counterexamples import authored_challenges


def test_what_there_is_about_a_result(api: TestClient) -> None:
    about = api.get("/api/connexions/T2.23").json()
    assert about["document"] and about["questionari"]
    assert about["demostracions"] == [{"id": "weierstrass", "titol": "El màxim s'assoleix"}]
    assert about["reptes"] == [] and all(e.startswith("t") for e in about["exercicis"])
    assert "schwarz-trencat" in {c["id"] for c in api.get("/api/connexions/T5.6").json()["reptes"]}


@pytest.mark.parametrize(
    "challenge", [c for c in authored_challenges().specs.values() if c.reserved_theory], ids=lambda c: c.id
)
def test_an_item_with_the_solution_of_a_challenge_does_not_say_so(api: TestClient, challenge: Spec) -> None:
    for item in set(challenge.reserved_theory) - set(challenge.theory):
        assert challenge.id not in {c["id"] for c in api.get(f"/api/connexions/{item}").json()["reptes"]}


def test_nobody_can_ask_what_there_is_about_an_exercise(api: TestClient) -> None:
    """Its document has the whole solution: the link comes with the reply that closes it."""
    assert api.get("/api/connexions/t2-4c").status_code == 404
    assert api.get("/api/connexions/T9.999").status_code == 404


def test_a_result_that_a_challenge_only_uses_does_not_lead_to_it(api: TestClient) -> None:
    """Its three challenges are about the hessian of T6.19."""
    assert api.get("/api/connexions/T6.10").json()["reptes"] == []
    assert len(api.get("/api/connexions/T6.19").json()["reptes"]) == 3
    assert api.get("/api/connexions/T3.8").json()["reptes"]  # a definition: every challenge that uses it
