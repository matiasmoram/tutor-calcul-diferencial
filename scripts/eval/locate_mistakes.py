"""Does the diagnosis find the mistake, and only when there is one?

The step-by-step documents of Troba l'error give solutions whose mistake and step are known. A student sends one up to
the wrong step, and another sends the same with the right text.

Usage: uv run python scripts/eval/locate_mistakes.py [out.json] [--cases 40] [--seed 1] [--topic 6]
"""

import argparse
import asyncio
import json
import random
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from dotenv import load_dotenv

from core.course.domain.entities.course import Course
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.tutoring.domain.exceptions import ModelOutputException
from core.tutoring.domain.values.chat_message import ChatMessage
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.infra.llm_diagnoser import LLMDiagnoser
from settings import BACKEND_DIR, ROOT_DIR, Config

CONCURRENCY = 8


@dataclass(frozen=True)
class Case:
    document: str
    exercise: str
    step: str
    mistake: str  # its explanation; empty in the right version
    text: str


@dataclass(frozen=True)
class Result:
    case: Case
    states: dict[str, str]
    mistakes: list[str]
    other_mistake: str

    @property
    def blamed(self) -> bool:
        return self.states.get(self.case.step) == "erroni"

    @property
    def credited(self) -> bool:
        return self.states.get(self.case.step) == "completat"

    @property
    def says_a_mistake(self) -> bool:
        return bool(self.mistakes) or "erroni" in self.states.values()


def pairs(topic: str) -> Iterator[tuple[Case, Case]]:
    for path in sorted((BACKEND_DIR / "generats" / "errades").glob(f"t{topic}-*/**/*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("format") != "per_parts":
            continue
        before: list[str] = []
        for part in doc["parts"]:
            if part.get("error") and part.get("pas"):
                source = (doc["id"], doc["exercici"], part["pas"])
                wrong = "\n".join([*before, *part["fragments_errats"]])
                yield (
                    Case(*source, part["error"]["explicacio"], wrong),
                    Case(*source, "", "\n".join([*before, *part["fragments"]])),
                )
            before += part["fragments"]


async def diagnose(case: Case, course: Course, diagnoser: LLMDiagnoser) -> Result:
    ex = course.exercise(case.exercise)
    said = [ChatMessage.from_student(case.text)]
    diagnosis, _ = await diagnoser.diagnose(ex, SessionState(), said, [t.item_id for t in ex.theory])
    return Result(case, dict(diagnosis.step_state_map()), diagnosis.detected_mistakes, diagnosis.other_mistake)


def report(results: list[Result]) -> None:
    for name, rows in (
        ("with a mistake", [r for r in results if r.case.mistake]),
        ("right", [r for r in results if not r.case.mistake]),
    ):
        print(
            f"{name:15s} n {len(rows):3d}  its step marked wrong {sum(r.blamed for r in rows):3d}  "
            f"some mistake said {sum(r.says_a_mistake for r in rows):3d}  its step credited {sum(r.credited for r in rows):3d}"
        )


async def main(args: argparse.Namespace) -> None:
    load_dotenv(ROOT_DIR / ".env")
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    diagnoser = LLMDiagnoser(RetryingLLMClient(make_llm_client(Config())), course)
    found = list(pairs(args.topic))
    chosen = random.Random(args.seed).sample(found, min(args.cases, len(found)))
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(case: Case) -> Result | None:
        async with gate:
            try:
                return await diagnose(case, course, diagnoser)
            except ModelOutputException as e:  # report and go on with the others
                print(f"FAILED {case.document}: {e}", flush=True)
                return None

    results = [r for r in await asyncio.gather(*(one(c) for pair in chosen for c in pair)) if r is not None]
    if args.out:
        args.out.write_text(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    report(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--cases", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--topic", default="*", help="1 to 6; all by default")
    asyncio.run(main(parser.parse_args()))
