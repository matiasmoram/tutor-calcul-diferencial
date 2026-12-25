"""Mistakes made editing the YAML by hand stop the load with a message that says where, instead of losing content."""

from pathlib import Path

import pytest

from core.course.domain.exceptions import InvalidCourseContentException
from core.course.infra.yaml_course_source import YamlCourseSource

THEORY = """
tema: 1
titol: Topologia
seccions: [{id: a, titol: Oberts}]
items:
- {id: T1.1, tipus: definicio, num: 1, seccio: a, enunciat: Un obert., nom: null}
"""
SHEET = """
llista: {id: l1, etiqueta: L1, titol: Llista 1, descripcio: '', tema: 1, tipus: mixt, format: text}
problemes:
- num: 3
  font: Examen
  exercicis:
  - id: t1-3a
    apartat: a
    tipus: calcul
    enunciat: Calcula-ho.
    teoria: [T1.1]
    resultat: {valor: '2'}
    passos: [{id: p1, titol: Suma, objectiu: Sumar., idea: Es sumen., detall: 1 + 1}]
"""
CATALOGUE = "concepcions: [{id: c1, nom: Confon obert i tancat, descripcio: ''}]\n"


def _source(root: Path, theory: str = THEORY, sheet: str = SHEET, catalogue: str = CATALOGUE) -> YamlCourseSource:
    for name, text in {"teoria/tema1.yaml": theory, "exercicis/l1.yaml": sheet, "concepcions.yaml": catalogue}.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return YamlCourseSource(root / "exercicis", root / "teoria")


def test_an_exercise_takes_what_it_does_not_say_from_its_problem_and_sheet(tmp_path: Path) -> None:
    course = _source(tmp_path).load()
    exercise = course.exercise("t1-3a")
    assert (exercise.label, exercise.topic, exercise.source, exercise.sheet_id) == ("3(a)", 1, "Examen", "l1")
    assert course.sheet("l1").exercise_ids == ["t1-3a"] == course.sheet("l1").problems[0].exercise_ids
    assert course.theory_item("T1.1").name == ""  # `null` in the file
    assert list(course.misconceptions) == ["c1"]


def test_a_course_without_a_catalogue_of_misconceptions_loads(tmp_path: Path) -> None:
    source = _source(tmp_path)
    (tmp_path / "concepcions.yaml").unlink()
    assert source.load().misconceptions == {}


@pytest.mark.parametrize(
    ("repeated", "message"),
    [
        ({"teoria/tema2.yaml": THEORY}, r"duplicate theory id T1\.1 in .*tema2"),
        ({"exercicis/l2.yaml": SHEET}, "duplicate list id l1 in .*l2"),
        ({"exercicis/l2.yaml": SHEET.replace("id: l1,", "id: l2,")}, "duplicate exercise id t1-3a in .*l2"),
        ({"concepcions.yaml": CATALOGUE.replace("[", "[{id: c1, nom: x, descripcio: ''}, ")}, "misconception id c1"),
    ],
    ids=["theory", "sheet", "exercise", "misconception"],
)
def test_a_repeated_id_does_not_replace_the_first(tmp_path: Path, repeated: dict[str, str], message: str) -> None:
    source = _source(tmp_path)
    for name, text in repeated.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(InvalidCourseContentException, match=message):
        source.load()


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"theory": "- a\n"}, "expected a mapping"),
        ({"theory": THEORY.replace("tema: 1", "tema: un")}, "'tema' must be an integer"),
        ({"theory": THEORY.replace("items:\n-", "items:\n ")}, "'items' must be a list"),
        ({"sheet": SHEET.replace("llista:", "llistes:")}, "missing key 'llista'"),
        ({"sheet": SHEET.replace("resultat: {valor: '2'}", "resultat: '2'")}, "'resultat' must be a mapping"),
    ],
    ids=["not a mapping", "not a number", "not a list", "missing key", "result not a mapping"],
)
def test_a_file_with_the_wrong_shape_says_what_is_wrong(tmp_path: Path, changed: dict[str, str], message: str) -> None:
    with pytest.raises(InvalidCourseContentException, match=message):
        _source(tmp_path, **changed).load()
