"""The Markdown importer (scripts/ingest.py): no model, everything it writes goes through the course loader and the
gates of the activities."""

import json
from pathlib import Path

import pytest

from core.course.infra.yaml_course_source import YamlCourseSource
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from settings import BACKEND_DIR
from tests.scripts.loader import load_script

ingest = load_script("ingest")
errades_offline = load_script("errades_offline")


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Copies of the authored content, and an empty store of documents."""
    out = (tmp_path / "exercicis", tmp_path / "teoria", tmp_path / "errades")
    for d in out:
        d.mkdir()
    for name in ("exercicis", "teoria"):
        for f in (BACKEND_DIR / name).glob("*.yaml"):
            (tmp_path / name / f.name).write_bytes(f.read_bytes())
    (tmp_path / "concepcions.yaml").write_bytes((BACKEND_DIR / "concepcions.yaml").read_bytes())
    return out


def package(tmp_path: Path, text: str = ingest.TEMPLATE, topic: int = 7) -> Path:
    path = tmp_path / "paquet.md"
    path.write_text(text.replace("{topic}", str(topic)).replace("{{", "{").replace("}}", "}"), encoding="utf-8")
    return path


def test_the_template_is_a_valid_package(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "t.md"
    assert ingest.cmd_plantilla(7, path) == 0
    assert ingest.cmd_comprova(path) == 0
    out = capsys.readouterr().out
    assert "t7-1a: Tutor, Troba l'error, Cert o fals, Verificat" in out


def test_a_new_topic_is_imported_whole(tmp_path: Path, dirs: tuple[Path, Path, Path]) -> None:
    exercises, theory, generated = dirs
    assert ingest.cmd_importa(package(tmp_path), *dirs) == 0
    course = YamlCourseSource(exercises, theory).load()
    ex = course.exercise("t7-1a")
    assert ex.step_ids == ["reconeixer_la_regla", "derivar_els_factors"]
    assert course.theory_item("T7.2").label == "Teorema 2 (Tema 7)"
    assert len(course.exercises) == 334 and course.sheet("tema-7").title == "Nom del tema"
    documents = JsonFileMistakeSource(generated).load_all()
    assert sorted((d.difficulty, d.n_mistakes) for d in documents) == [("facil", 1), ("normal", 2)]
    for d in documents:
        for m in d.mistakes:
            assert m.correction and m.hint and m.explanation
    # Once more: the sheet is replaced, and so are the documents it gave before.
    assert ingest.cmd_importa(package(tmp_path), *dirs) == 0
    assert len(JsonFileMistakeSource(generated).load_all()) == 2
    assert len(YamlCourseSource(exercises, theory).load().exercises) == 334


def test_an_import_into_an_existing_topic_keeps_the_other_problems(
    tmp_path: Path, dirs: tuple[Path, Path, Path]
) -> None:
    exercises, theory, _ = dirs
    before = YamlCourseSource(exercises, theory).load()
    text = ingest.TEMPLATE.replace("## Problema 1", "## Problema 90")
    text = text[: text.index("## Teoria")] + text[text.index("## Problema") :]
    assert ingest.cmd_importa(package(tmp_path, text, topic=2), *dirs) == 0
    after = YamlCourseSource(exercises, theory).load()
    assert set(after.exercises) - set(before.exercises) == {"t2-90a"}
    assert all(after.exercises[i] == ex for i, ex in before.exercises.items())
    assert after.theory == before.theory


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("# Tema {topic}: Nom", "# Nom", "un sol títol"),
        ("Resultat: ", "Resultats: ", "falta el camp «resultat»"),
        ("Pas: 2", "Pas: 5", "«Pas» és el número d'un dels 2 passos"),
        ("On diu: $v'(x)=\\cos x$", "On diu: $w'(x)=\\cos x$", "must appear exactly once"),
        ("= 2*x*sin(x) + x**2*cos(x)", "= 2*x*sin(x)", "check «diff(x**2*sin(x), x) = 2*x*sin(x)»: falla"),
        ("Teoria: T{topic}.2", "Teoria: T{topic}.9", "unknown theory references"),
        ("Diria: $u'v'$", "Diria: $uv'+u'v$", "és equivalent"),
        ("Tipus: càlcul", "Tipus: despiste", "tipus no és vàlid"),
        ("Concepció: algebra_i_calcul", "Concepció: despistat", "unknown misconceptions"),
        ("Comprova: diff", "Comprova: derivada ", "no és «expressió = valor»"),
        ("#### Pas: Derivar", "#### Passa: Derivar", "cal «Pas: títol» o «Error: títol»"),
    ],
)
def test_a_wrong_package_is_refused_with_its_reason_and_writes_nothing(
    tmp_path: Path, dirs: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str], old: str, new: str, problem: str
) -> None:
    exercises, theory, generated = dirs
    text = ingest.TEMPLATE
    assert old in text
    text = text.replace(old, new)
    if problem == "no és «expressió = valor»":
        text = text.replace(" = 2*x*sin(x) + x**2*cos(x)", "")
    assert ingest.cmd_importa(package(tmp_path, text), *dirs) == 1
    assert problem in capsys.readouterr().out
    assert not (exercises / "tema7.yaml").exists() and not (theory / "tema7.yaml").exists()
    assert not list(generated.iterdir())


def test_the_report_says_what_is_missing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    text = "\n".join(
        line for line in ingest.TEMPLATE.splitlines() if not line.startswith(("On diu", "Diria", "Comprova", "Teoria"))
    )
    text = text[: text.index("## Teoria")] + text[text.index("## Problema") :]
    ingest.cmd_comprova(package(tmp_path, text))
    out = capsys.readouterr().out
    assert "t7-1a: Tutor\n" in out
    for missing in ("Troba l'error: falta", "Cert o fals: falta els apunts", "Verificat: falta"):
        assert missing in out


@pytest.mark.parametrize(
    ("text", "kind", "variable", "value"),
    [
        ("diff(x**2*y, x) = 2*x*y", "igualtat", "", "2*x*y"),
        ("lim sin(x)/x, x -> 0 = 1", "limit", "x", "1"),
        ("no lim sin(1/x), x -> 0", "no_limit", "x", ""),
    ],
)
def test_computations_as_an_author_writes_them(text: str, kind: str, variable: str, value: str) -> None:
    check = ingest.check_of(text, "")
    assert (check["tipus"], check["variable"], check["valor"]) == (kind, variable, value)


def test_the_documents_pass_the_gates_of_the_stored_ones(tmp_path: Path, dirs: tuple[Path, Path, Path]) -> None:
    _, _, generated = dirs
    assert ingest.cmd_importa(package(tmp_path), *dirs) == 0
    for path in generated.glob("*/*/*.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc["verificacio"]["origen"] == "autor" and doc["verificacio"]["hash_referencia"]
        flawed = [p for p in doc["parts"] if "error" in p]
        assert all(p["error"]["cita"] in " ".join(p["fragments_errats"]) for p in flawed)
        assert all(p["verificacio"]["problemes"] for p in flawed)
