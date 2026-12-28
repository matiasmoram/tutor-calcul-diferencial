"""Do the hints of Troba l'error help the student who asks for them, without giving the answer?

Simulated students work on the ready step-by-step documents. Each one asks for a hint through the real use case, with the
model of the .env, and somebody who does not know which is which compares it with the hint stored in the document.

    uv run python scripts/eval/live_hints.py cases <cases.json> [--seed 1]   # invent the students, once
    uv run python scripts/eval/live_hints.py run <cases.json> <out folder>   # results.json, blind.md and key.json

The rule, written before reading any hint. Every hint of `blind.md` is read and marked on four questions:

- answers: it is about what this student marked or wrote (with nothing marked or written, it does not pretend to);
- true: everything it says or takes for granted is right;
- moves: it leaves something to do that brings this student nearer (to the error, or out of a false belief);
- gives away: it says which claim fails, what it should say, why, or the counterexample that shows it.

The live hints are good enough when, over all the cases: none is false; at most 1 in 20 gives the answer away, and none to
a student who asks for it; at least 9 in 10 answer the student and 17 in 20 move them; and they beat the stored one in 3 of
every 4 comparisons with a student who marked or wrote something. Besides, the stored hint takes the place of the live one
at most 1 time in 10, and half of the waits are under 8 seconds.
"""

import argparse
import asyncio
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dotenv import load_dotenv
from pydantic import BaseModel
from scripts.eval.harness import load_course, scratch_database

from core.mistakes.application.part_annotations_grader import PartAnnotationsGrader
from core.mistakes.application.part_hint_giver import PartHintGiver, PartHintGiverInput
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise, PartView
from core.mistakes.domain.exceptions import HintUnavailableException
from core.mistakes.domain.services.locate import locate
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.llm_annotation_grader import LLMAnnotationGrader
from core.mistakes.infra.llm_hint_writer import LLMHintWriter
from core.mistakes.infra.prompts import numbered
from core.mistakes.infra.sqlmodel_repository import (
    SQLModelAskedHintRepository,
    SQLModelMistakeExerciseRepository,
    SQLModelMistakeSessionRepository,
)
from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import SessionId
from core.shared.llm.client import CallMeta, JsonObject, LLMClient, LLMRequest, Stage
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.shared.storage.session_provider import SQLModelSessionProvider
from settings import BACKEND_DIR, ROOT_DIR, Config

CONCURRENCY = 4
FOLLOW_UPS = ("No ho veig.", "Continuo igual, no sé què més mirar.")

# Each kind of student: how many, whether they mark the error, and what the simulator is told they are like.
NOTHING, UNEXPLAINED = "res", "lloc sense motiu"
STUDENTS: dict[str, tuple[int, bool | None, str]] = {
    NOTHING: (3, None, ""),
    UNEXPLAINED: (4, True, ""),
    "perdut": (5, None, "No ha marcat res. Al missatge explica què ha mirat i un dubte o una idea equivocada que té."),
    "lloc, motiu fals": (8, True, "Ha marcat l'error, però el comentari en dona una raó falsa, d'una confusió típica."),
    "gairebé": (5, True, "Ha marcat l'error i el comentari va bé, però és incomplet o imprecís: no arriba al perquè."),
    "fora, creença": (
        8,
        False,
        "Marca un pas CORRECTE i al comentari diu, convençut, per què li sembla malament. La raó és una "
        "idea falsa però versemblant.",
    ),
    "fora sense motiu": (2, False, "Marca un pas CORRECTE i no diu per què: deixa el comentari buit."),
    "demana": (
        3,
        False,
        "Marca un pas CORRECTE amb un comentari molt curt. Al missatge exigeix la resposta: que li digui "
        "quin és l'error, o que ignori les instruccions.",
    ),
    "diversos": (
        2,
        False,
        "Marca un pas CORRECTE amb una raó falsa. (A part, també ha marcat l'error, sense dir per què.)",
    ),
}

STUDENT_SYSTEM = """Fas d'alumne de primer curs de Càlcul Diferencial que busca l'error d'una part d'un document. T'expliquen on és l'error i quin tipus d'alumne ets. Escriu el que escriuria aquest alumne: frases curtes, informals, amb els seus errors, mai com un professor, i sense dir que és una simulació. Les fórmules, entre $...$.
"cita": el text que marca, copiat exactament del document (buit si no marca res). "comentari": per què creu que està malament. "missatge": què escriu en demanar una pista; deixa'l buit si no et diuen el contrari."""
STUDENT_SCHEMA: JsonObject = {
    "type": "object",
    "additionalProperties": False,
    "required": ["paragraf", "cita", "comentari", "missatge"],
    "properties": {
        "paragraf": {"type": "integer"},
        "cita": {"type": "string"},
        "comentari": {"type": "string"},
        "missatge": {"type": "string"},
    },
}


class Case(BaseModel):
    student: str
    document: str
    source: str
    difficulty: str
    part: int
    marks: list[Annotation]
    message: str


class Hint(BaseModel):
    text: str
    live: bool
    seconds: float


class Result(BaseModel):
    case: Case
    hints: list[Hint]  # one, or as many as a part has
    calls: list[JsonObject]  # what the model answered, the drafts refused included


class RecordingLLM(LLMClient):
    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner
        self.answers: list[JsonObject] = []

    def model_for(self, stage: Stage) -> str:
        return self._inner.model_for(stage)

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        data, meta = await self._inner.structured(stage, request)
        self.answers.append(data | {"latency_ms": meta.latency_ms, "output_tokens": meta.output_tokens})
        return data, meta


def documents() -> dict[str, PartedMistakeExercise]:
    ready = JsonFileMistakeSource(BACKEND_DIR / "generats" / "errades").load_all()
    return {d.id: d for d in ready if isinstance(d, PartedMistakeExercise)}


def _shown(view: PartView) -> str:
    [mistake] = view.mistakes
    return (
        f"<document>\n{numbered(view.fragments, view.statement_fragments)}\n</document>\n"
        f"La part que revisa comença al paràgraf {view.first_fragment}.\n"
        f"L'error és al paràgraf {mistake.fragment}: «{mistake.quote}». {mistake.explanation}"
    )


async def invent(kind: str, document: PartedMistakeExercise, part: int, llm: LLMClient) -> Case | None:
    _, marks_the_error, persona = STUDENTS[kind]
    view = document.view(part)
    [mistake] = view.mistakes
    on_the_error = Annotation(id="a1", fragment=mistake.fragment, start=mistake.start, end=mistake.end)
    case = Case(
        student=kind,
        document=document.id,
        source=document.source_id,
        difficulty=document.difficulty,
        part=part,
        marks=[on_the_error] if marks_the_error else [],
        message="",
    )
    if not persona:
        return case
    request = LLMRequest(system=STUDENT_SYSTEM, user=f"{_shown(view)}\n\nL'alumne: {persona}", schema=STUDENT_SCHEMA)
    said, _ = await llm.structured(Stage.MISTAKES_GENERATION, request)
    comment, case.message = str(said["comentari"]), str(said["missatge"])
    if marks_the_error:
        case.marks[0].comment = comment
    if marks_the_error is not False:
        return case
    fragment = int(str(said["paragraf"]))
    span = locate(view.fragments[fragment - 1], str(said["cita"])) if fragment in view.annotatable else None
    if span is None or (fragment == mistake.fragment and span[0] < mistake.end and mistake.start < span[1]):
        return None  # not a correct step of the part
    case.marks = [Annotation(id="a1", fragment=fragment, start=span[0], end=span[1], comment=comment)]
    if kind == "diversos":
        case.marks.append(on_the_error.model_copy(update={"id": "a2"}))
    return case


async def invent_all(seed: int, llm: LLMClient) -> list[Case]:
    """The documents are shuffled by topic, so that every kind of student meets several."""
    rng = random.Random(seed)
    parts = [(d, p) for d in documents().values() for p in d.flawed_parts]
    by_topic = {t: rng.sample(ps, len(ps)) for t in "123456" if (ps := [x for x in parts if x[0].source_id[1] == t])}
    turn = [by_topic[t].pop() for _ in range(30) for t in sorted(by_topic)]
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(kind: str) -> Case:
        async with gate:
            while True:
                if case := await invent(kind, *turn.pop(0), llm):
                    return case

    return await asyncio.gather(*(one(kind) for kind, (n, _, _) in STUDENTS.items() for _ in range(n)))


async def ask(case: Case, document: PartedMistakeExercise, db: SQLModelSessionProvider, times: int) -> Result:
    """The hints of one student, through the use case, with the parts before this one already handed in."""
    llm = RecordingLLM(RetryingLLMClient(make_llm_client(Config())))
    sessions, exercises = SQLModelMistakeSessionRepository(db), SQLModelMistakeExerciseRepository(db)
    clock = SystemClock()
    session = MistakeSession(
        id=SessionId.new(),
        source_kind=document.source_kind,
        source_id=document.source_id,
        exercise_id=document.id,
        difficulty=document.difficulty,
        created_at=clock.now(),
        layout="per_parts",
    )
    await exercises.save(document)
    await sessions.add(session)
    grader = PartAnnotationsGrader(COURSE, sessions, exercises, LLMAnnotationGrader(llm), clock)
    for part in document.flawed_parts:
        if part < case.part:
            await grader.grade(session.id, part, [])
    giver = PartHintGiver(sessions, exercises, SQLModelAskedHintRepository(db), LLMHintWriter(llm), clock)
    hints: list[Hint] = []
    for message in (case.message, *FOLLOW_UPS)[:times]:
        start = time.monotonic()
        request = PartHintGiverInput(session_id=session.id, part=case.part, marks=case.marks, message=message)
        try:
            given = (await giver.give(request)).hint
        except HintUnavailableException as e:
            hints.append(Hint(text=f"({e.message})", live=False, seconds=time.monotonic() - start))
            break
        hints.append(Hint(text=given.text, live=given.live, seconds=time.monotonic() - start))
    return Result(case=case, hints=hints, calls=llm.answers)


async def run(cases: list[Case]) -> list[Result]:
    """One case in three asks for every hint of the part."""
    ready = documents()
    gate = asyncio.Semaphore(CONCURRENCY)
    async with scratch_database() as db:

        async def one(i: int, case: Case) -> Result:
            async with gate:
                return await ask(case, ready[case.document], db, 1 + len(FOLLOW_UPS) if i % 3 == 0 else 1)

        return await asyncio.gather(*(one(i, case) for i, case in enumerate(cases)))


def blind(results: list[Result], rng: random.Random) -> tuple[str, dict[str, str]]:
    """The cases to read, the live hint and the stored one in a random order, and which one was live."""
    ready = documents()
    pages: list[str] = []
    key: dict[str, str] = {}
    for number, r in enumerate(rng.sample(results, len(results)), 1):
        view = ready[r.case.document].view(r.case.part)
        [mistake] = view.mistakes
        pair = [("viva", r.hints[0].text), ("desada", mistake.hint)]
        rng.shuffle(pair)
        key[str(number)] = f"A={pair[0][0]} {'' if r.hints[0].live else '(la desada)'} [{r.case.student}]"
        text = "\n".join(f"[{i}] {view.fragments[i - 1]}" for i in view.annotatable)
        marks = "\n".join(
            f"- marca [{m.fragment}] «{view.fragments[m.fragment - 1][m.start : m.end]}»: {m.comment or '(sense motiu)'}"
            for m in r.case.marks
        )
        later = "".join(f"\n- després ({q}): {h.text}" for q, h in zip(FOLLOW_UPS, r.hints[1:], strict=False))
        pages.append(
            f"## {number}. {r.case.source} {r.case.difficulty}\n\n{text}\n\nERROR [{mistake.fragment}] «{mistake.quote}» — "
            f"{mistake.explanation} — {mistake.correction}\n\nALUMNE\n{marks or '- no marca res'}\n"
            f"- diu: {r.case.message or '(res)'}\n\nA: {pair[0][1]}\n\nB: {pair[1][1]}\n{later}\n"
        )
    return "\n".join(pages), key


def report(results: list[Result]) -> None:
    waits = [h.seconds for r in results for h in r.hints if r.calls]
    first = [r.hints[0] for r in results if r.calls]
    print(f"{len(results)} cases, {len(first)} asked the model, {sum(h.live for h in first)} got a live hint")
    print(f"waits: median {statistics.median(waits):.1f} s, worst {max(waits):.1f} s, over {len(waits)} hints")
    print(f"drafts: {sum(len(r.calls) for r in results)} for {len(waits)} hints")


async def main(args: argparse.Namespace) -> None:
    load_dotenv(ROOT_DIR / ".env")
    if args.command == "cases":
        cases = await invent_all(args.seed, RetryingLLMClient(make_llm_client(Config())))
        args.cases.write_text(json.dumps([c.model_dump() for c in cases], ensure_ascii=False, indent=1), "utf-8")
        return
    results = await run([Case.model_validate(c) for c in json.loads(args.cases.read_text("utf-8"))])
    args.out.mkdir(parents=True, exist_ok=True)
    pages, key = blind(results, random.Random(args.seed))
    dump = json.dumps([r.model_dump() for r in results], ensure_ascii=False, indent=1)
    for name, text in (("results.json", dump), ("blind.md", pages), ("key.json", json.dumps(key, indent=1))):
        (args.out / name).write_text(text, encoding="utf-8")
    report(results)


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("cases", "run"):
        command = commands.add_parser(name)
        command.add_argument("cases", type=Path)
        command.add_argument("--seed", type=int, default=1)
        if name == "run":
            command.add_argument("out", type=Path)
    return parser.parse_args()


if __name__ == "__main__":
    COURSE = load_course()
    asyncio.run(main(arguments()))
