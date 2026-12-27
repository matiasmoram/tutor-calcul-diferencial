from pathlib import Path
from typing import Any

import pytest
import yaml

from core.proofs.domain.entities.proof import Proof
from core.proofs.domain.exceptions import InvalidOrderException, InvalidProofContentException
from core.proofs.domain.services.marking import mark
from core.proofs.domain.values.ids import LineKey
from core.proofs.infra.yaml_proof_source import YamlProofSource
from tests.core.proofs.builders import raw_line, raw_proof
from tests.fixtures.course import authored_course
from tests.fixtures.proofs import authored_proofs

LINES = [raw_line("a"), raw_line("b", ["a"])]


def _load(directory: Path, *proofs: dict[str, Any]) -> None:
    (directory / "tema6.yaml").write_text(yaml.safe_dump({"demostracions": list(proofs)}), encoding="utf-8")
    YamlProofSource(directory).load()


def test_the_authored_proofs_name_items_and_misconceptions_that_exist() -> None:
    course = authored_course()
    authored_proofs().check_references(course.theory, course.misconceptions)
    for proof in authored_proofs().proofs.values():
        assert course.theory_item(proof.theory).proof, f"{proof.id}: the notes do not prove {proof.theory}"


def test_an_unknown_item_or_misconception_fails_the_check() -> None:
    catalog, course = authored_proofs(), authored_course()
    with pytest.raises(InvalidProofContentException, match=r"T6\.13"):
        catalog.check_references(set(course.theory) - {"T6.13"}, course.misconceptions)
    with pytest.raises(InvalidProofContentException, match="compacitat"):
        catalog.check_references(course.theory, set(course.misconceptions) - {"compacitat"})


@pytest.mark.parametrize(
    ("lines", "reason"),
    [
        ([raw_line("a"), raw_line("b", ["c"])], "«b» fa servir línies que no té abans: c"),
        ([raw_line("a", ["b"]), raw_line("b", ["a"])], "«a» fa servir línies que no té abans: b"),
        ([raw_line("a"), raw_line("a")], "línies repetides: a"),
        ([raw_line("a"), raw_line("no")], "línies repetides: no"),
        ([raw_line("a", part="A"), raw_line("b", part="B"), raw_line("c", part="A")], "parts estan barrejades"),
    ],
    ids=["unknown dependency", "cycle", "repeated line", "same id as a wrong line", "mixed parts"],
)
def test_inconsistent_lines_do_not_load(tmp_path: Path, lines: list[dict[str, Any]], reason: str) -> None:
    with pytest.raises(InvalidProofContentException, match=reason):
        _load(tmp_path, raw_proof(lines))


def test_a_wrong_line_without_its_question_does_not_load(tmp_path: Path) -> None:
    with pytest.raises(InvalidProofContentException, match="pregunta"):
        _load(tmp_path, raw_proof(LINES, falses=[{"id": "no", "text": "Falsa."}]))


def test_a_question_whose_right_option_does_not_exist_does_not_load(tmp_path: Path) -> None:
    question = {"text": "Per què?", "opcions": ["Sí.", "No."], "bona": 2, "ajuda": "Torna-hi."}
    with pytest.raises(InvalidProofContentException, match="no hi ha l'opció 2"):
        _load(tmp_path, raw_proof(LINES, preguntes=[question]))


def test_a_repeated_proof_does_not_load(tmp_path: Path) -> None:
    with pytest.raises(InvalidProofContentException, match="«prova» repetida"):
        _load(tmp_path, raw_proof(LINES), raw_proof(LINES))


def test_the_shuffled_lines_are_never_an_answer() -> None:
    for proof in authored_proofs().proofs.values():
        shown = list(proof.shuffled.values())
        assert len(shown) == len(proof.lines) + len(proof.wrong)
        right = [line for line in shown if line in proof.lines]
        assert mark(proof, right).outcome != "completa", proof.id


def test_the_key_of_a_line_changes_with_its_text() -> None:
    before = Proof.model_validate(raw_proof(LINES))
    after = Proof.model_validate(raw_proof([LINES[0], LINES[1] | {"text": "Una altra."}]))
    assert len(before.shuffled.keys() & after.shuffled.keys()) == 2  # the first line and the wrong one
    with pytest.raises(InvalidOrderException):
        after.lines_of(before.shuffled)


def test_an_order_with_a_repeated_or_unknown_line_is_refused() -> None:
    proof = Proof.model_validate(raw_proof(LINES))
    key = next(iter(proof.shuffled))
    with pytest.raises(InvalidOrderException):
        proof.lines_of([key, key])
    with pytest.raises(InvalidOrderException):
        proof.lines_of([LineKey("0" * 12)])
