"""Recorded turns answered again by the current code: how many drafts the guard rejects, why, and what the student gets.

The diagnosis of each turn is the recorded one, so two versions of the policy, the prompts or the guard are compared on
the same input. Spends real calls (writer and guard).

Usage: python scripts/eval/guard_replay.py <out.json> <simulation folder> [--actions a,b] [--per-action 30] [--seed 1]
"""

import argparse
import asyncio
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from core.course.domain.entities.course import Course
from core.course.infra.yaml_course_source import YamlCourseSource
from core.shared.domain.clock import SystemClock
from core.shared.domain.ids import SessionId
from core.shared.llm.client import LLMClient
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.tutoring.application.turn_handler import TurnHandler, TurnHandlerInput
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.entities.tutor_turn import TutorTurn
from core.tutoring.domain.ports import Diagnoser
from core.tutoring.domain.values.chat_message import ChatMessage
from core.tutoring.domain.values.diagnosis import Diagnosis
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.turn_trace import CheckedDraft, ModelCall, TurnTrace
from core.tutoring.infra.llm_reply_judge import LLMReplyJudge
from core.tutoring.infra.llm_reply_writer import LLMReplyWriter
from settings import BACKEND_DIR, ROOT_DIR, Config

CONCURRENCY = 8


class RecordedDiagnoser(Diagnoser):
    def __init__(self, diagnosis: Diagnosis) -> None:
        self._diagnosis = diagnosis

    async def diagnose(self, ex, state, history, concept_ids):  # type: ignore[no-untyped-def]
        return self._diagnosis, ModelCall(stage="diagnosis", model="recorded", latency_ms=0)


class OneSession:
    """The part of the repository a turn uses, over one session in memory."""

    def __init__(self, session: TutorSession) -> None:
        self._session = session

    async def get(self, _: SessionId) -> TutorSession:
        return self._session

    async def claim_turn(self, *_: object) -> bool:
        return True

    async def release_turn(self, *_: object) -> None: ...

    async def save_turn(self, session: TutorSession, turn: TutorTurn, _: float) -> None: ...


def recorded(folder: Path) -> list[dict[str, Any]]:
    """Every recorded turn: the exercise, the conversation before it, the student's message and the trace."""
    turns = []
    for path in sorted(folder.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "torns" not in data:
            continue
        history: list[ChatMessage] = []
        for t in data["torns"]:
            if not t.get("tutor") or not t.get("trace"):
                break
            turns.append(
                {"file": path.name, "exercise": data["exercici"], "history": list(history), "text": t["alumne"]}
                | {"trace": TurnTrace.model_validate(t["trace"])}
            )
            history += [ChatMessage.from_student(t["alumne"]), ChatMessage.from_tutor(t["tutor"])]
    return turns


def sample(turns: list[dict[str, Any]], actions: list[str], per_action: int, seed: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    by_action = defaultdict(list)
    for t in turns:
        by_action[t["trace"].plan.action].append(t)
    chosen = []
    for action in actions or sorted(by_action):
        pool = by_action[action]
        chosen += rng.sample(pool, min(per_action, len(pool)))
    return chosen


async def replay(turn: dict[str, Any], course: Course, llm: LLMClient) -> dict[str, Any]:
    trace: TurnTrace = turn["trace"]
    session = TutorSession(
        id=SessionId.generate(),
        exercise_id=turn["exercise"],
        history=turn["history"],
        state=SessionState.model_validate(trace.previous_state.model_dump()),
        created_at=0,
        updated_at=0,
    )
    handler = TurnHandler(
        course,
        OneSession(session),  # type: ignore[arg-type]
        RecordedDiagnoser(trace.diagnosis),
        LLMReplyWriter(llm),
        LLMReplyJudge(llm, course),
        SystemClock(),
    )
    out = await handler.handle(TurnHandlerInput(session_id=session.id, text=turn["text"]))
    now = out.trace
    drafts = [a for a in now.attempts if isinstance(a, CheckedDraft)]
    return {
        "file": turn["file"],
        "exercise": turn["exercise"],
        "recorded_action": trace.plan.action,
        "action": now.plan.action,
        "level": now.plan.hint_level,
        "student": turn["text"],
        "message": out.message,
        "fallback": now.fallback,
        "tolerated": now.tolerated is not None,
        "attempts": len(now.attempts),
        "latency_ms": now.latency_ms,
        "rejected": [
            {
                "message": a.message,
                "code": a.deterministic_problems,
                "violations": a.verdict.violations if a.verdict else [],
                "why": a.verdict.explanation if a.verdict else "",
            }
            for a in drafts
            if not a.approved
        ],
    }


def report(results: list[dict[str, Any]]) -> None:
    def line(name: str, rows: list[dict[str, Any]]) -> str:
        n = len(rows)
        first = sum(r["attempts"] == 1 and not r["fallback"] for r in rows)
        reasons = Counter(
            v
            for r in rows
            for d in r["rejected"]
            for v in (d["violations"] or ["codi" if d["code"] else "sense motiu"])
        )
        late = sorted(r["latency_ms"] for r in rows)
        return (
            f"{name:22s} n {n:3d}  first {100 * first / n:4.0f} %  drafts {sum(r['attempts'] for r in rows) / n:.2f}  "
            f"tolerated {sum(r['tolerated'] for r in rows)}  fallback {sum(r['fallback'] for r in rows)}  p50 {late[n // 2] / 1000:.1f} s  p90 "
            f"{late[int(n * 0.9)] / 1000:.1f} s  {dict(reasons.most_common(5))}"
        )

    if not results:
        print("nothing replayed")
        return
    by_action = defaultdict(list)
    for r in results:
        by_action[r["recorded_action"]].append(r)
    for action, rows in sorted(by_action.items()):
        print(line(action, rows))
    print(line("ALL", results))


async def main(args: argparse.Namespace) -> None:
    load_dotenv(ROOT_DIR / ".env")
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    llm = RetryingLLMClient(make_llm_client(Config()))
    turns = sample(recorded(args.folder), args.actions.split(",") if args.actions else [], args.per_action, args.seed)
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(turn: dict[str, Any]) -> dict[str, Any] | None:
        async with gate:
            try:
                return await replay(turn, course, llm)
            except Exception as e:  # report and go on with the others
                print(f"FAILED {turn['file']}: {type(e).__name__}: {e}", flush=True)
                return None

    results = [r for r in await asyncio.gather(*map(one, turns)) if r is not None]
    args.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    report(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--actions", default="", help="comma-separated plan actions; all by default")
    parser.add_argument("--per-action", type=int, default=30)
    parser.add_argument("--seed", type=int, default=1)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # the Windows console defaults to cp1252
    asyncio.run(main(parser.parse_args()))
