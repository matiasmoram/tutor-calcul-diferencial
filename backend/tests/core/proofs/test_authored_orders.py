"""Which orders of the authored proofs are accepted. To reject an order that holds is the worst fault of this activity, so
the marking is compared with the dependencies themselves, and the number of accepted orders with the one counted by hand:
a dependency added or removed changes it, and has to be argued again."""

from collections.abc import Iterator, Sequence
from itertools import groupby, pairwise, permutations

import pytest

from core.proofs.domain.entities.proof import Proof, ProofLine
from core.proofs.domain.services.marking import mark
from tests.fixtures.proofs import authored_proof, authored_proofs

ACCEPTED = {
    "weierstrass": 2,
    "implicita-a-parametrica": 11,
    "parametrica-a-implicita": 24,
    "grafica-es-varietat": 3,
    "espai-tangent": 16,
    "espai-normal": 84,
    "extrem-condicionat": 3,
    "cas-no-condicionat": 1,
    "multiplicadors-de-lagrange": 48,
    "hessiana-sobre-la-varietat": 3,
    "condicio-suficient-de-maxim": 60,
}
BRUTE_FORCE_MAX = 8  # 40 320 orders
SHORT = [p.id for p in authored_proofs().proofs.values() if len(p.lines) <= BRUTE_FORCE_MAX]

type Order = tuple[ProofLine, ...]


def _holds(order: Sequence[ProofLine]) -> bool:
    """The definition, with no reading from the top: every line after what it uses, and each part in one stretch."""
    place = {line.id: i for i, line in enumerate(order)}
    stretches = [part for part, _ in groupby(line.part for line in order if line.part)]
    return all(place[u] < place[line.id] for line in order for u in line.uses) and len(stretches) == len(set(stretches))


def _accepted(proof: Proof, start: Order = ()) -> Iterator[Order]:
    """The accepted orders, line by line: only a beginning that holds can go on."""
    outcome = mark(proof, start).outcome
    if outcome == "completa":
        yield start
    elif outcome == "incompleta":
        for line in proof.lines:
            if line not in start:
                yield from _accepted(proof, (*start, line))


def test_every_proof_has_its_orders_counted() -> None:
    assert set(ACCEPTED) == set(authored_proofs().proofs)


@pytest.mark.parametrize("proof_id", SHORT)
def test_the_marking_accepts_exactly_the_orders_that_hold(proof_id: str) -> None:
    proof = authored_proof(proof_id)
    accepted = 0
    for order in permutations(proof.lines):
        complete = mark(proof, order).outcome == "completa"
        assert complete == _holds(order), [line.id for line in order]
        accepted += complete
    assert accepted == ACCEPTED[proof_id]


@pytest.mark.parametrize("proof_id", ACCEPTED)
def test_the_accepted_orders(proof_id: str) -> None:
    proof = authored_proof(proof_id)
    accepted = set(_ids(o) for o in _accepted(proof))
    assert len(accepted) == ACCEPTED[proof_id]
    assert _ids(proof.lines) in accepted  # the order of the notes
    for order in _accepted(proof):
        assert _holds(order)
        # Every neighbour of an accepted order is accepted exactly when it holds: the set is closed, none is missed.
        for i in range(len(order) - 1):
            swapped = (*order[:i], order[i + 1], order[i], *order[i + 2 :])
            assert (_ids(swapped) in accepted) == _holds(swapped)


@pytest.mark.parametrize("proof_id", ACCEPTED)
def test_a_wrong_line_is_rejected_in_any_position(proof_id: str) -> None:
    proof = authored_proof(proof_id)
    for wrong in proof.wrong:
        for i in range(len(proof.lines) + 1):
            result = mark(proof, [*proof.lines[:i], wrong, *proof.lines[i:]])
            assert (result.outcome, result.position) == ("falsa", i)


@pytest.mark.parametrize("proof_id", ACCEPTED)
def test_every_line_leads_to_the_conclusion(proof_id: str) -> None:
    """The last line is the only one no other uses: any other would be accepted after the proof has ended."""
    proof = authored_proof(proof_id)
    used = {u for line in proof.lines for u in line.uses}
    assert [line.id for line in proof.lines if line.id not in used] == [proof.lines[-1].id]


def test_the_two_inclusions_of_the_tangent_space_do_not_mix() -> None:
    proof = authored_proof("espai-tangent")
    for order in _accepted(proof):
        parts = [line.part for line in order if line.part]
        assert sum(a != b for a, b in pairwise(parts)) == 1


def _ids(order: Sequence[ProofLine]) -> tuple[str, ...]:
    return tuple(line.id for line in order)
