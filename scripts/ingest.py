"""New content from a text file, with no model: a topic, its notes and its exercises, in Markdown.

  plantilla <tema> <out.md>        a template to fill in
  comprova <paquet.md> ...         reads and checks the package and says, exercise by exercise, which activities it
                                   gives and what is missing for the others. Writes nothing
  importa <paquet.md> ...          if there is no problem, writes backend/exercicis/temaN.yaml (and
                                   backend/teoria/temaN.yaml when the package has notes) and the "troba l'error"
                                   documents the exercises give by themselves (backend/generats/errades). A problem
                                   number that exists is replaced whole; the rest of the file is kept
  informe                          the same activity report over the exercises already in the repository

What each activity needs:
  Tutor            statement, result, 2 steps (objective, idea, detail) and 2 common mistakes with their question
  Troba l'error    the above, and for each error a step with "On diu" / "Diria": facil 1, normal 2, dificil 3 steps
  Cert o fals      notes of the topic (then scripts/afirmacions_offline.py)
  Verificat        at least one "Comprova": a computation sympy confirms

The format is the one `plantilla` writes: headings name the blocks, "Camp: valor" lines their fields, and the lines
that follow a field belong to it. Everything is validated by the same code that loads the course.
"""

import argparse
import hashlib
import io
import random
import re
import sys
import tempfile
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from check_fitxes import run_checks
from errades_offline import GENERATED_DIR
from pydantic import ValidationError

from core.course.domain.entities.course import Course
from core.course.domain.entities.exercise import Exercise
from core.course.domain.entities.theory_item import KIND_NAMES
from core.course.domain.exceptions import CourseException
from core.course.domain.services.sheet_checks import sheet_problems
from core.course.infra.yaml_course_source import YamlCourseSource
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import AuthoredDocumentException
from core.mistakes.domain.services.authored_document import ORIGIN, authored_document, possible_difficulties
from core.mistakes.domain.values.mistake_source import ProblemSource
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.prompts import reference_hash
from core.shared.math.latex_vocabulary import dollars_balanced, unknown_commands
from settings import BACKEND_DIR

type Raw = dict[str, Any]

EXERCISES_DIR = BACKEND_DIR / "exercicis"
THEORY_DIR = BACKEND_DIR / "teoria"
ACTIVITIES = ("Tutor", "Troba l'error", "Cert o fals", "Verificat")
FIELDS = (
    "descripcio", "teoria", "teoria reservada", "resultat", "comprova", "fuites", "objectiu", "idea", "detall",
    "pregunta", "pas", "on diu", "diria", "tipus", "correccio", "indicacio", "nota", "seccio", "pagina",
    "demostracio", "problemes", "font", "concepcio",
)  # fmt: skip
REPEATED = ("comprova", "fuites")  # one value per line, and the field may appear again
_HEADING = re.compile(r"^(#{1,4})\s+(.*\S)\s*$")
_FIELD = re.compile(r"^([A-ZÀ-Ý][^\W\d_]*(?: [a-zà-ÿ]+)?)\s*:\s?(.*)$")
_KINDS = {name.lower(): kind for kind, name in KIND_NAMES.items()}


class PackageError(Exception):
    """The package cannot be read; the message says the line."""


def plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", plain(text)).strip("_")[:40] or "x"


# ---------------------------------------------------------------- reading: blocks of headings, text and fields


@dataclass
class Block:
    level: int
    title: str
    line: int
    text: str = ""
    fields: dict[str, list[str]] = field(default_factory=dict)
    children: list["Block"] = field(default_factory=list)

    @property
    def where(self) -> str:
        return f"línia {self.line} («{self.title}»)"

    def one(self, name: str, required: bool = False) -> str:
        values = self.fields.get(name, [])
        if required and not (values and values[0]):
            raise PackageError(f"{self.where}: falta el camp «{name}»")
        return values[0] if values else ""

    def many(self, name: str) -> list[str]:
        return [v.strip() for value in self.fields.get(name, []) for v in value.splitlines() if v.strip()]


def read_blocks(text: str) -> Block:
    """The package as a tree of blocks. A field's value goes on until the next field or heading."""
    root = Block(level=0, title="", line=0)
    stack = [root]
    current: str | None = None
    for n, line in enumerate(text.splitlines(), 1):
        if m := _HEADING.match(line):
            block = Block(level=len(m.group(1)), title=m.group(2), line=n)
            while stack[-1].level >= block.level:
                stack.pop()
            stack[-1].children.append(block)
            stack.append(block)
            current = None
            continue
        block = stack[-1]
        m = _FIELD.match(line)
        name = plain(m.group(1)) if m else ""
        if m and name in FIELDS:
            if name in block.fields and name not in REPEATED:
                raise PackageError(f"línia {n}: el camp «{name}» es repeteix a «{block.title}»")
            block.fields.setdefault(name, []).append(m.group(2))
            current = name
        elif current is not None:
            block.fields[current][-1] += f"\n{line}"
        else:
            block.text += f"{line}\n"
    for b in walk(root):
        b.text = b.text.strip()
        b.fields = {k: [v.strip() for v in values] for k, values in b.fields.items()}
    return root


def walk(block: Block) -> Iterator[Block]:
    yield block
    for c in block.children:
        yield from walk(c)


# ---------------------------------------------------------------- blocks -> the raw form of the YAML files

_LIMIT = re.compile(r"^(no )?lim(?:it)?\s+(.+?),\s*([a-z])\s*->\s*([^\s=]+)(?:\s*=\s*(.+))?$", re.IGNORECASE)


def check_of(text: str, where: str) -> Raw:
    """`diff(x**2*y, x) = 2*x*y`, `lim sin(x)/x, x -> 0 = 1` or `no lim sin(1/x), x -> 0`."""
    check: Raw = {"descripcio": text.strip()}
    if m := _LIMIT.match(text.strip()):
        negated, expression, variable, point, value = m.groups()
        if bool(negated) == bool(value):
            raise PackageError(f"{where}: «{text}»: «lim …» porta «= valor» i «no lim …» no en porta")
        check |= {"tipus": "no_limit" if negated else "limit", "expressio": expression.strip()}
        return check | {"variable": variable, "punt": point, "costat": "ambdos", "valor": (value or "").strip()}
    left, _, right = text.partition("=")
    if not left.strip() or not right.strip():
        raise PackageError(f"{where}: «{text}» no és «expressió = valor», «lim …» ni «no lim …»")
    check |= {"tipus": "igualtat", "expressio": left.strip(), "variable": "", "punt": ""}
    return check | {"costat": "ambdos", "valor": right.strip()}


def checks_of(block: Block) -> list[Raw]:
    return [check_of(v, block.where) for v in block.many("comprova")]


def refs_of(block: Block, name: str) -> list[str]:
    return [r for r in re.split(r"[,\s]+", block.one(name)) if r]


def step_of(block: Block, title: str, taken: set[str]) -> Raw:
    step_id = slug(title)
    if step_id in taken:
        raise PackageError(f"{block.where}: ja hi ha un pas amb aquest títol")
    taken.add(step_id)
    step: Raw = {"id": step_id, "titol": title}
    step |= {k: block.one(k, required=True) for k in ("objectiu", "idea", "detall")}
    step |= {"fuites": block.many("fuites"), "teoria": refs_of(block, "teoria")}
    if checks := checks_of(block):
        step["comprovacions"] = checks
    return step


def mistake_of(block: Block, title: str, steps: Sequence[Raw]) -> Raw:
    mistake: Raw = {
        "id": slug(title),
        "descripcio": block.one("descripcio") or block.text or title,
        "pregunta": block.one("pregunta", required=True),
        "concepcio": block.one("concepcio") or None,
    }
    if "on diu" not in block.fields and "diria" not in block.fields:
        return mistake
    number = block.one("pas", required=True)
    if not number.isdigit() or not 1 <= int(number) <= len(steps):
        raise PackageError(f"{block.where}: «Pas» és el número d'un dels {len(steps)} passos, no «{number}»")
    slip: Raw = {
        "pas": steps[int(number) - 1]["id"],
        "original": block.one("on diu", required=True),
        "nou": block.one("diria"),
        "tipus": plain(block.one("tipus") or "calcul").replace(" ", "_"),
    }
    if correction := block.one("correccio"):
        slip["correccio"] = correction
    return mistake | {"edicio": slip}


def exercise_of(block: Block, topic: int, number: int) -> Raw:
    m = re.match(r"^([a-z])\)", block.title)
    part = m.group(1) if m else None
    taken: set[str] = set()
    steps: list[Raw] = []
    mistakes: list[Raw] = []
    for child in block.children:
        head, _, title = child.title.partition(":")
        if plain(head) == "pas" and title.strip():
            steps.append(step_of(child, title.strip(), taken))
        elif plain(head) == "error" and title.strip():
            mistakes.append(mistake_of(child, title.strip(), steps))
        else:
            raise PackageError(f"{child.where}: cal «Pas: títol» o «Error: títol»")
    if not block.text:
        raise PackageError(f"{block.where}: falta l'enunciat")
    result: Raw = {"valor": block.one("resultat", required=True), "fuites": block.many("fuites")}
    if checks := checks_of(block):
        result["comprovacions"] = checks
    return {
        "id": f"t{topic}-{number}{part or ''}",
        "apartat": part,
        "tipus": "teoric" if "teoric" in plain(block.title) else "calcul",
        "enunciat": block.text,
        "indicacio": block.one("indicacio") or None,
        "teoria": refs_of(block, "teoria"),
        "teoria_reservada": refs_of(block, "teoria reservada"),
        "resultat": result,
        "passos": steps,
        "errors_comuns": mistakes,
        "nota_professor": block.one("nota"),
    }


def problem_of(block: Block, topic: int) -> Raw:
    m = re.match(r"^Problema\s+(\d+)$", block.title)
    if m is None:
        raise PackageError(f"{block.where}: cal «Problema N»")
    if not block.children:
        raise PackageError(f"{block.where}: no té cap exercici («### càlcul», «### a) teòric»…)")
    number = int(m.group(1))
    return {
        "num": number,
        "font": block.one("font") or None,
        "preambul": block.text,
        "indicacio": block.one("indicacio") or None,
        "exercicis": [exercise_of(c, topic, number) for c in block.children],
    }


def item_of(block: Block, topic: int) -> Raw:
    m = re.match(r"^(\S+)\s+(\d+)(?::\s*(.*))?$", block.title)
    kind = _KINDS.get(m.group(1).lower()) if m else None
    if m is None or kind is None:
        raise PackageError(f"{block.where}: cal «<tipus> <número>: nom» (tipus: {', '.join(KIND_NAMES.values())})")
    page = block.one("pagina")
    return {
        "id": f"T{topic}.{m.group(2)}",
        "tipus": kind,
        "num": int(m.group(2)),
        "seccio": block.one("seccio"),
        "pagina": int(page) if page.isdigit() else None,
        "nom": (m.group(3) or "").strip(),
        "enunciat": block.text,
        "demostracio": block.one("demostracio"),
        "problemes": refs_of(block, "problemes"),
    }


@dataclass
class Package:
    topic: int
    title: str
    description: str
    problems: list[Raw]
    items: list[Raw]


def read_package(text: str) -> Package:
    tops = read_blocks(text).children
    m = re.match(r"^Tema\s+([1-9]\d?):\s*(.+)$", tops[0].title) if len(tops) == 1 else None
    if m is None:
        raise PackageError("el paquet ha de tenir un sol títol «# Tema N: nom»")
    topic = int(m.group(1))
    problems: list[Raw] = []
    items: list[Raw] = []
    for block in tops[0].children:
        if plain(block.title) == "teoria":
            items += [item_of(c, topic) for c in block.children]
        else:
            problems.append(problem_of(block, topic))
    numbers = [p["num"] for p in problems]
    if len(set(numbers)) != len(numbers):
        raise PackageError(f"hi ha números de problema repetits: {sorted(numbers)}")
    return Package(topic, m.group(2).strip(), tops[0].one("descripcio") or tops[0].text, problems, items)


# ---------------------------------------------------------------- merging into the authored files


def merged_sheet(package: Package, path: Path) -> Raw:
    if path.exists():
        data: Raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    else:
        header = {
            "id": f"tema-{package.topic}",
            "etiqueta": f"Tema {package.topic}",
            "titol": package.title,
            "descripcio": package.description,
            "tema": package.topic,
            "tipus": "mixt",
            "format": "text",
        }
        data = {"llista": header, "problemes": []}
    replaced = {p["num"] for p in package.problems}
    kept = [p for p in data["problemes"] if p["num"] not in replaced]
    return data | {"problemes": sorted([*kept, *package.problems], key=lambda p: p["num"])}


def merged_theory(package: Package, path: Path) -> Raw | None:
    """None: the package brings no notes."""
    if not package.items:
        return None
    if path.exists():
        data: Raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    else:
        data = {"tema": package.topic, "titol": package.title, "seccions": [], "items": []}
    ids = {i["id"] for i in package.items}
    return data | {"items": [*(i for i in data["items"] if i["id"] not in ids), *package.items]}


class _Dumper(yaml.SafeDumper):
    pass


def _string(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    # Formulas are full of backslashes and colons: a block keeps them readable and as written.
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|" if "\n" in value or "$" in value else None)


_Dumper.add_representer(str, _string)


def dump(data: Raw) -> str:
    return yaml.dump(data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=10_000)


@dataclass
class Loaded:
    package: Package
    sheet: str  # the new content of exercicis/temaN.yaml
    theory: str | None  # and of teoria/temaN.yaml, when it changes
    course: Course
    exercises: list[Exercise]  # the package's


def load_package(path: Path, exercises_dir: Path, theory_dir: Path) -> Loaded:
    """The package merged into a copy of the authored content and loaded as the server loads it."""
    package = read_package(path.read_text(encoding="utf-8"))
    name = f"tema{package.topic}.yaml"
    sheet = dump(merged_sheet(package, exercises_dir / name))
    notes = merged_theory(package, theory_dir / name)
    theory = dump(notes) if notes is not None else None
    with tempfile.TemporaryDirectory() as tmp:
        copies = {Path(tmp, "exercicis"): exercises_dir, Path(tmp, "teoria"): theory_dir}
        for target, source in copies.items():
            target.mkdir()
            for f in source.glob("*.yaml"):
                (target / f.name).write_bytes(f.read_bytes())
        Path(tmp, "exercicis", name).write_text(sheet, encoding="utf-8")
        if theory is not None:
            Path(tmp, "teoria", name).write_text(theory, encoding="utf-8")
        course = YamlCourseSource(*copies, misconceptions=exercises_dir.parent / "concepcions.yaml").load()
    ids = [e["id"] for p in package.problems for e in p["exercicis"]]
    return Loaded(package, sheet, theory, course, [course.exercise(i) for i in ids])


# ---------------------------------------------------------------- what the content gives


def activities(ex: Exercise, course: Course) -> dict[str, str]:
    """Activity -> "" when the exercise gives it, or what is missing."""
    missing: dict[str, list[str]] = {a: [] for a in ACTIVITIES}
    if len(ex.steps) < 2:
        missing["Tutor"].append(f"2 passos (en té {len(ex.steps)})")
    if len(ex.common_mistakes) < 2:
        missing["Tutor"].append(f"2 errors comuns (en té {len(ex.common_mistakes)})")
    if not possible_difficulties(ex):
        missing["Troba l'error"].append("2 passos i un error amb «On diu» / «Diria»")
    if not any(it.topic == ex.topic for it in course.theory.values()):
        missing["Cert o fals"].append("els apunts del tema")
    if not ex.checks:
        missing["Verificat"].append("una «Comprova»")
    if untagged := [m.id for m in ex.common_mistakes if m.misconception is None]:
        missing["Tutor"].append(f"la «Concepció» dels errors {', '.join(untagged)}")
    return {a: "; ".join(m) for a, m in missing.items()}


def print_report(exercises: Sequence[Exercise], course: Course) -> None:
    for ex in exercises:
        found = activities(ex, course)
        ready = [a for a, m in found.items() if not m]
        levels = ", ".join(possible_difficulties(ex))
        print(f"{ex.id}: {', '.join(ready) or 'res encara'}{f' (troba l’error: {levels})' if levels else ''}")
        for a, m in found.items():
            if m:
                print(f"    {a}: falta {m}")


def documents(ex: Exercise, course: Course, now: float) -> tuple[list[PartedMistakeExercise], list[str]]:
    """Every "troba l'error" document the sheet gives by itself. The same sheet always picks the same errors."""
    source = ProblemSource.of(course, ex)
    out: list[PartedMistakeExercise] = []
    problems: list[str] = []
    for difficulty in possible_difficulties(ex):
        seed = int(hashlib.sha256(f"{ex.id}:{difficulty}".encode()).hexdigest()[:8], 16)
        try:
            out.append(authored_document(source, difficulty, random.Random(seed), now, reference_hash(source)))
        except AuthoredDocumentException as e:
            problems += [f"troba l'error: {r}" for r in e.reasons]
    return out, list(dict.fromkeys(problems))


def package_problems(loaded: Loaded, now: float) -> list[str]:
    out: list[str] = []
    for item in loaded.package.items:
        for name in ("enunciat", "demostracio"):
            if not dollars_balanced(item[name]):
                out.append(f"{item['id']}: {name}: LaTeX mal tancat ($)")
            if unknown := unknown_commands(item[name]):
                out.append(f"{item['id']}: {name}: ordres LaTeX desconegudes: {', '.join(sorted(unknown))}")
    for ex in loaded.exercises:
        out += [f"{ex.id}: {p}" for p in sheet_problems(ex, loaded.course)]
        out += [f"{ex.id}: {p}" for p in documents(ex, loaded.course, now)[1]]
    return out + run_checks(loaded.exercises)


# ---------------------------------------------------------------- commands


def load_and_check(path: Path, exercises_dir: Path, theory_dir: Path) -> tuple[Loaded | None, list[str]]:
    try:
        loaded = load_package(path, exercises_dir, theory_dir)
    except (PackageError, CourseException) as e:
        return None, [str(e)]
    except ValidationError as e:
        return None, [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
    return loaded, package_problems(loaded, time.time())


def cmd_comprova(path: Path, exercises_dir: Path = EXERCISES_DIR, theory_dir: Path = THEORY_DIR) -> int:
    loaded, problems = load_and_check(path, exercises_dir, theory_dir)
    if loaded is not None:
        print_report(loaded.exercises, loaded.course)
    for p in problems:
        print(f"PROBLEMA {p}")
    print(f"{path.name}: {len(problems)} problemes")
    return 1 if problems else 0


def cmd_importa(
    path: Path,
    exercises_dir: Path = EXERCISES_DIR,
    theory_dir: Path = THEORY_DIR,
    generated_dir: Path = GENERATED_DIR,
) -> int:
    loaded, problems = load_and_check(path, exercises_dir, theory_dir)
    if loaded is None or problems:
        for p in problems:
            print(f"PROBLEMA {p}")
        print(f"{path.name}: no importat")
        return 1
    name = f"tema{loaded.package.topic}.yaml"
    (exercises_dir / name).write_text(loaded.sheet, encoding="utf-8", newline="\n")
    if loaded.theory is not None:
        (theory_dir / name).write_text(loaded.theory, encoding="utf-8", newline="\n")
    files = JsonFileMistakeSource(generated_dir)
    written = 0
    for ex in loaded.exercises:
        # The documents this sheet gave before are replaced; those written or reviewed otherwise stay.
        for old in (generated_dir / ex.id).glob("*/*.json"):
            if yaml.safe_load(old.read_text(encoding="utf-8"))["verificacio"]["origen"] == ORIGIN:
                old.unlink()
        for document in documents(ex, loaded.course, time.time())[0]:
            files.save(document)
            written += 1
    print_report(loaded.exercises, loaded.course)
    print(f"{path.name}: {len(loaded.exercises)} exercicis i {written} documents de troba l'error importats")
    return 0


def cmd_informe() -> int:
    course = YamlCourseSource(EXERCISES_DIR, THEORY_DIR).load()
    reports = [activities(ex, course) for ex in course.exercises.values()]
    for a in ACTIVITIES:
        print(f"{a:14s} {sum(not r[a] for r in reports)}/{len(reports)} exercicis")
    counts = Counter(m.misconception for ex in course.exercises.values() for m in ex.common_mistakes)
    print(f"\nErrors comuns per concepció ({len(course.misconceptions)} al catàleg):")
    for mid, n in counts.most_common():
        name = course.misconceptions[mid].name if mid in course.misconceptions else "(sense concepció)"
        print(f"  {n:4d}  {name}")
    return 0


TEMPLATE = r"""# Tema {topic}: Nom del tema

Descripció de la llista de problemes.

## Teoria

### Definició 1: Nom de la definició
Text de la definició, amb fórmules entre $...$.

Secció: {topic}.1
Pàgina: 2

### Teorema 2: Nom del teorema
Enunciat del teorema.

Secció: {topic}.1
Pàgina: 3
Demostració: La demostració (opcional).

## Problema 1
Text comú a tots els apartats (opcional).

### a) càlcul
Enunciat de l'apartat: calculeu la derivada de $f(x)=x^2\sin x$.

Teoria: T{topic}.1
Resultat: $f'(x)=2x\sin x+x^2\cos x$.
Comprova: diff(x**2*sin(x), x) = 2*x*sin(x) + x**2*cos(x)

#### Pas: Reconèixer la regla
Objectiu: Decidir quina regla de derivació s'aplica.
Idea: La funció és un producte de dues funcions derivables.
Detall: La funció és el producte de $u(x)=x^2$ i $v(x)=\sin x$, totes dues derivables a $\mathbb{{R}}$. Per la regla del producte, la derivada és $u'v+uv'$.
Teoria: T{topic}.2

#### Pas: Derivar els factors
Objectiu: Calcular la derivada de cada factor i ajuntar-les.
Idea: Deriva cada factor per separat i substitueix a la regla del producte.
Detall: Els factors tenen derivades $u'(x)=2x$ i $v'(x)=\cos x$. Substituint-les, $f'(x)=2x\sin x+x^2\cos x$.

#### Error: Multiplica les derivades
Descripció: Creu que la derivada d'un producte és el producte de les derivades.
Pregunta: Quina és la regla per derivar un producte de dues funcions?
Pas: 1
On diu: $u'v+uv'$
Diria: $u'v'$
Tipus: teorema mal aplicat
Concepció: reciproc_i_condicions
Correcció: La derivada d'un producte és $u'v+uv'$.

#### Error: Signe del cosinus
Descripció: Deriva $\sin x$ com $-\cos x$.
Pregunta: El sinus creix o decreix a prop de $0$? Quin signe hi ha de tenir la seva derivada?
Concepció: algebra_i_calcul
Pas: 2
On diu: $v'(x)=\cos x$
Diria: $v'(x)=-\cos x$
Tipus: càlcul
"""


def cmd_plantilla(topic: int, out: Path) -> int:
    out.write_text(TEMPLATE.format(topic=topic), encoding="utf-8", newline="\n")
    print(f"wrote {out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["plantilla", "comprova", "importa", "informe"])
    parser.add_argument("args", nargs="*")
    args = parser.parse_args()
    if args.command == "informe":
        return cmd_informe()
    if args.command == "plantilla":
        if len(args.args) != 2 or not args.args[0].isdigit():
            parser.error("plantilla needs <tema> <out.md>")
        return cmd_plantilla(int(args.args[0]), Path(args.args[1]))
    if not args.args:
        parser.error(f"{args.command} needs at least one package")
    commands: dict[str, Callable[[Path], int]] = {"comprova": cmd_comprova, "importa": cmd_importa}
    return max(commands[args.command](Path(p)) for p in args.args)


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
