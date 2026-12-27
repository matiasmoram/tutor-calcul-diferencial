from core.proofs.domain.entities.proof import Proof
from core.proofs.domain.services.marking import MIXED_PARTS, mark
from core.proofs.domain.values.mark import Mark
from tests.core.proofs.builders import proof_of, raw_line


def _mark(proof: Proof, order: str) -> Mark:
    by_id = {line.id: line for line in proof.shown}
    return mark(proof, [by_id[i] for i in order.split()])


DIAMOND = proof_of(raw_line("a"), raw_line("b", ["a"]), raw_line("c", ["a"]), raw_line("d", ["b", "c"]))
PARTS = proof_of(
    raw_line("a1", part="A"),
    raw_line("a2", ["a1"], part="A"),
    raw_line("b1", part="B"),
    raw_line("b2", ["b1"], part="B"),
    raw_line("free"),
    raw_line("end", ["a2", "b2", "free"]),
)


def test_every_order_that_respects_the_dependencies_is_complete() -> None:
    assert _mark(DIAMOND, "a b c d") == _mark(DIAMOND, "a c b d") == Mark(outcome="completa")


def test_a_beginning_that_holds_is_incomplete_not_wrong() -> None:
    assert _mark(DIAMOND, "a c") == Mark(outcome="incompleta")


def test_a_gap_names_what_the_line_uses_and_asks_where_it_comes_from() -> None:
    result = _mark(DIAMOND, "a b d c")
    assert (result.outcome, result.position) == ("salt", 2)
    assert result.feedback == "Aquesta línia fa servir això, que encara no tens: el de c. D'on surt?"


def test_a_wrong_line_is_reported_where_it_is_with_its_question() -> None:
    assert _mark(DIAMOND, "a no b") == Mark(outcome="falsa", position=1, feedback="Segur?")


def test_the_marking_stops_at_the_first_line_that_fails() -> None:
    assert _mark(DIAMOND, "b no a").position == 0


def test_two_parts_do_not_mix_in_either_order() -> None:
    assert _mark(PARTS, "a1 b1") == Mark(outcome="parts", position=1, feedback=MIXED_PARTS)
    assert _mark(PARTS, "b1 b2 a1 a2 free end").outcome == "completa"


def test_a_line_outside_the_parts_can_go_inside_one() -> None:
    assert _mark(PARTS, "a1 free a2 b1 b2 end").outcome == "completa"
