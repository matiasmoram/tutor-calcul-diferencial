from pathlib import Path

import pytest
import yaml

from core.counterexamples.domain.entities.spec import SpecCatalog
from core.counterexamples.domain.exceptions import InvalidSpecContentException
from core.counterexamples.domain.values.properties import PROPERTIES
from core.counterexamples.infra.yaml_spec_source import YamlSpecSource
from settings import BACKEND_DIR
from tests.fixtures.counterexamples import authored_challenges
from tests.fixtures.course import authored_course


def test_every_cited_item_of_the_notes_exists() -> None:
    authored_challenges().check_theory(authored_course().theory)


def test_every_challenge_and_property_is_tied_to_the_notes() -> None:
    catalog = authored_challenges()
    assert set(catalog.property_theory) == set(PROPERTIES)
    for spec in catalog.specs.values():
        assert spec.theory, spec.id
        # The items that already solve the challenge are never shown before the student passes.
        assert not set(spec.theory) & set(spec.reserved_theory), spec.id


def test_a_missing_item_fails_the_check() -> None:
    catalog = authored_challenges()
    broken = SpecCatalog(specs=catalog.specs, property_theory={**catalog.property_theory, "continua": ["T9.99"]})
    with pytest.raises(InvalidSpecContentException, match=r"T9.99"):
        broken.check_theory(authored_course().theory)


def test_a_missing_item_of_a_challenge_fails_the_check() -> None:
    catalog = authored_challenges()
    spec = next(iter(catalog.specs.values())).model_copy(update={"theory": ["T9.99"], "tested": None})
    broken = SpecCatalog(specs={**catalog.specs, spec.id: spec}, property_theory=catalog.property_theory)
    with pytest.raises(InvalidSpecContentException, match=r"T9.99"):
        broken.check_theory(authored_course().theory)


def test_a_challenge_puts_to_the_test_one_result_of_its_theory() -> None:
    catalog, theory = authored_challenges(), authored_course().theory
    assert all(theory[s.tested].is_result for s in catalog.specs.values() if s.tested)
    spec = next(iter(catalog.specs.values())).model_copy(update={"tested": "T5.6"})
    broken = SpecCatalog(specs={**catalog.specs, spec.id: spec}, property_theory=catalog.property_theory)
    with pytest.raises(InvalidSpecContentException, match=r"T5\.6"):
        broken.check_theory(theory)


def test_a_property_without_its_definition_in_the_notes_fails_the_check() -> None:
    catalog = authored_challenges()
    used = next(iter(catalog.specs.values())).properties[0]
    broken = SpecCatalog(specs=catalog.specs, property_theory={**catalog.property_theory, used: []})
    with pytest.raises(InvalidSpecContentException, match=used):
        broken.check_theory(authored_course().theory)


def test_a_repeated_or_incomplete_challenge_does_not_load(tmp_path: Path) -> None:
    raw = yaml.safe_load((BACKEND_DIR / "contraexemples" / "reptes.yaml").read_text(encoding="utf-8"))
    first = raw["reptes"][0]
    path = tmp_path / "reptes.yaml"
    path.write_text(yaml.safe_dump(raw | {"reptes": [first, first]}), encoding="utf-8")
    with pytest.raises(InvalidSpecContentException, match=f"«{first['id']}» repetit"):
        YamlSpecSource(path).load()
    path.write_text(yaml.safe_dump(raw | {"reptes": [{"id": first["id"]}]}), encoding="utf-8")
    with pytest.raises(InvalidSpecContentException, match=f"«{first['id']}» invàlid"):
        YamlSpecSource(path).load()
    path.write_text(yaml.safe_dump(raw | {"teoria_propietats": {"cap": ["T1.1"]}}), encoding="utf-8")
    with pytest.raises(InvalidSpecContentException, match="teoria_propietats invàlid"):
        YamlSpecSource(path).load()
