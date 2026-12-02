"""How well the graders judge answers whose right grade is known, built from the stored content itself.

"Cert o fals" (afirmacions): every statement answered with the right verdict and a justification that is
  correcta  the statement's own reference solution                  -> should be graded correcta
  altra     the reference solution of the next statement of the quiz -> should be rejected (incorrecta or absent)
  vaga      a sentence without mathematical content                 -> should be rejected
"Troba l'error" (errades): every declared error highlighted on its own words and explained with
  correcta  the declared correction and why                         -> should be graded correcta
  altra     the explanation of another error of the same activity   -> should be rejected
  vaga      a sentence that names nothing                           -> should be rejected

The answers go through the real use-case code (AnswersGrader / grade), with the configured provider and models:

  LLM_PROVIDER=gemini TUTOR_MODEL_QUIZ_GRADING=gemini-3.5-flash-lite \\
      uv run python scripts/eval/grading_study.py afirmacions --font tema-2 --dificultat facil --pausa 5

Reports the grades per condition, the false credits one by one, and the tokens. Writes data/eval/grading/<name>.json.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import sys
import time
from collections import Counter
from collections.abc import Sequence
from typing import Any

from dotenv import load_dotenv

from core.course.infra.yaml_course_source import YamlCourseSource
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_exercise import MistakeExercise
from core.mistakes.domain.services.grading import grade, locate_annotations
from core.mistakes.domain.services.sources import source_of
from core.mistakes.infra.json_file_source import JsonFileMistakeSource
from core.mistakes.infra.llm_annotation_grader import LLMAnnotationGrader
from core.quizzes.application.answers_grader import AnswersGrader
from core.quizzes.domain.entities.grading import Answer
from core.quizzes.domain.entities.quiz import Quiz
from core.quizzes.domain.services.sources import quiz_source
from core.quizzes.infra.json_quiz_files import JsonQuizFiles
from core.quizzes.infra.llm_answer_grader import LLMAnswerGrader
from core.quizzes.infra.llm_claim_extractor import LLMClaimExtractor
from core.quizzes.infra.sqlmodel_repository import SQLModelQuizRepository, SQLModelQuizSessionRepository
from core.quizzes.infra.sympy_check_evaluator import SympyCheckEvaluator
from core.shared.domain.clock import SystemClock
from core.shared.llm.client import CallMeta, JsonObject, LLMClient, LLMRequest, Stage
from core.shared.llm.infra.factory import make_llm_client
from core.shared.llm.infra.retrying_client import RetryingLLMClient
from core.shared.storage.session_provider import SQLModelSessionProvider, make_engine
from settings import BACKEND_DIR, ROOT_DIR, Config

CONDITIONS = ("correcta", "altra", "vaga")
VAGUE = "Crec que és així perquè és el que hem vist a classe i em sembla prou clar."
REJECTED = ("incorrecta", "absent")
OUT_DIR = ROOT_DIR / "data" / "eval" / "grading"

type Row = dict[str, Any]


class PacedClient(LLMClient):
    """One call at a time with a pause after each (free tiers limit requests per minute), counting tokens. The
    transcriber is not under study: it answers nothing, at no cost."""

    def __init__(self, inner: LLMClient, pause_s: float) -> None:
        self._inner = inner
        self._pause_s = pause_s
        self._lock = asyncio.Lock()
        self.calls: list[CallMeta] = []

    def model_for(self, stage: Stage) -> str:
        return self._inner.model_for(stage)

    async def structured(self, stage: Stage, request: LLMRequest) -> tuple[JsonObject, CallMeta]:
        if stage == Stage.QUIZ_EXTRACTION:
            return {"respostes": []}, CallMeta(stage=stage, model="none", latency_ms=0)
        async with self._lock:
            data, meta = await self._inner.structured(stage, request)
            self.calls.append(meta)
            await asyncio.sleep(self._pause_s)
        return data, meta


def quiz_answers(quiz: Quiz, condition: str) -> list[Answer]:
    statements = quiz.statements
    out: list[Answer] = []
    for i, s in enumerate(statements):
        # The whole quiz is shifted by one: every answer is right for its neighbour.
        neighbour = statements[(i + 1) % len(statements)]
        text = {"correcta": s.solution, "altra": neighbour.solution, "vaga": VAGUE}[condition]
        out.append(Answer(statement_id=s.id, verdict=s.verdict, justification=text[:4000]))
    return out


async def study_quizzes(llm: PacedClient, args: argparse.Namespace) -> list[Row]:
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    quizzes = [
        q
        for q in JsonQuizFiles(BACKEND_DIR / "generats" / "afirmacions").load_all()
        if (not args.font or q.source_id == args.font) and (not args.dificultat or q.difficulty == args.dificultat)
    ][: args.n]
    sessions = SQLModelSessionProvider(make_engine("sqlite+aiosqlite://"))  # never used: the answers are given here
    grader = AnswersGrader(
        course,
        SQLModelQuizSessionRepository(sessions),
        SQLModelQuizRepository(sessions),
        LLMAnswerGrader(llm),
        LLMClaimExtractor(llm),
        SympyCheckEvaluator(in_process=True),
        SystemClock(),
    )
    rows: list[Row] = []
    for quiz in quizzes:
        for condition in args.condicions:
            answers = quiz_answers(quiz, condition)
            result = await grader.grade_answers(quiz_source(course, quiz.source_id), quiz, answers, set())
            for a, s in zip(answers, result.statements, strict=True):
                rows.append(
                    {
                        "item": f"{quiz.source_id}:{quiz.difficulty}:{s.id}",
                        "condicio": condition,
                        "nota": s.justification,
                        "idees": s.ideas_present,
                        "feedback": s.feedback,
                        "resposta": a.justification,
                    }
                )
            print(f"  {quiz.source_id} {quiz.difficulty} {condition}: {[s.justification for s in result.statements]}")
    return rows


async def study_mistakes(llm: PacedClient, args: argparse.Namespace) -> list[Row]:
    course = YamlCourseSource(BACKEND_DIR / "exercicis", BACKEND_DIR / "teoria").load()
    docs = [
        d
        for d in JsonFileMistakeSource(BACKEND_DIR / "generats" / "errades").load_all()
        if isinstance(d, MistakeExercise)
        and (not args.font or d.source_id == args.font)
        and (not args.dificultat or d.difficulty == args.dificultat)
    ]
    step = max(1, len(docs) // args.n)
    docs = docs[::step][: args.n]
    reasons = [m.explanation for d in docs for m in d.mistakes]
    grader = LLMAnnotationGrader(llm)
    rows: list[Row] = []
    for k, doc in enumerate(docs):
        for condition in args.condicions:
            foreign = [r for r in reasons if r not in {m.explanation for m in doc.mistakes}]
            annotations = [
                Annotation(
                    id=m.id,
                    fragment=m.fragment,
                    start=m.start,
                    end=m.end,
                    comment={
                        "correcta": f"{m.explanation} {m.correction}",
                        "altra": foreign[(k * 7 + i) % len(foreign)] if foreign else VAGUE,
                        "vaga": "hi ha alguna cosa que no està bé",
                    }[condition][:1000],
                )
                for i, m in enumerate(doc.mistakes)
            ]
            located = locate_annotations(doc, annotations)
            source = source_of(course, doc.source_kind, doc.source_id)
            report, usage = await grader.grade(source, doc, located)
            graded = grade(doc, located, report, usage)
            for a in graded.annotations:
                rows.append(
                    {
                        "item": f"{doc.source_id}:{doc.difficulty}:{a.id}",
                        "condicio": condition,
                        "nota": a.explanation,
                        "feedback": a.feedback,
                        "resposta": next(x.comment for x in annotations if x.id == a.id),
                    }
                )
            print(f"  {doc.source_id} {doc.difficulty} {condition}: {[a.explanation for a in graded.annotations]}")
    return rows


def report(rows: Sequence[Row], calls: Sequence[CallMeta]) -> None:
    for condition in CONDITIONS:
        grades = Counter(r["nota"] for r in rows if r["condicio"] == condition)
        n = grades.total()
        if not n:
            continue
        if condition == "correcta":
            right, what = grades["correcta"], "graded correcta"
        else:
            right, what = sum(grades[g] for g in REJECTED), "rejected"
        print(f"{condition:9s} n={n:3d}  {what}: {right}/{n} ({100 * right / n:.0f}%)  {dict(grades)}")
    for r in rows:
        if r["condicio"] != "correcta" and r["nota"] not in REJECTED:
            print(f"  FALSE CREDIT {r['item']} ({r['condicio']}): {r['nota']} — {r['feedback'][:160]}")
        if r["condicio"] == "correcta" and r["nota"] in REJECTED:
            print(f"  FALSE REJECTION {r['item']}: {r['nota']} — {r['feedback'][:160]}")
    print(
        f"{len(calls)} calls, {sum(c.input_tokens for c in calls)} input tokens "
        f"({sum(c.cached_tokens for c in calls)} cached), {sum(c.output_tokens for c in calls)} output tokens"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("que", choices=["afirmacions", "errades"])
    ap.add_argument("--font", default="", help="only this source (tema-2, T2.12, t3-5)")
    ap.add_argument("--dificultat", default="")
    ap.add_argument("--condicions", nargs="+", choices=CONDITIONS, default=list(CONDITIONS))
    ap.add_argument("-n", type=int, default=3, help="quizzes or documents at most")
    ap.add_argument("--pausa", type=float, default=0.0, help="seconds after each call (free tiers)")
    ap.add_argument("--nom", default="", help="name of the JSON report")
    args = ap.parse_args()

    load_dotenv(ROOT_DIR / ".env")
    stage = Stage.QUIZ_GRADING if args.que == "afirmacions" else Stage.MISTAKES_GRADING
    llm = PacedClient(RetryingLLMClient(make_llm_client(Config())), args.pausa)
    print(f"{args.que}: {llm.model_for(stage)}")
    rows = asyncio.run((study_quizzes if args.que == "afirmacions" else study_mistakes)(llm, args))
    report(rows, llm.calls)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    name = args.nom or f"{args.que}-{llm.model_for(stage).replace('/', '_')}-{int(time.time())}"
    target = OUT_DIR / f"{name}.json"
    target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
