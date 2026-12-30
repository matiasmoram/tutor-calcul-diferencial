"""The tutor's assistants in LAMB: creates or updates them from the prompts of this code, and checks them.

    uv run python scripts/lamb_assistants.py sync    # create or update, publish, print LAMB_ASSISTANTS
    uv run python scripts/lamb_assistants.py check   # exit code 1 if LAMB holds anything else than this code

LAMB_BASE_URL and LAMB_SESSION_TOKEN come from the environment (.env). An API key cannot manage assistants: the token is
the one of a signed-in browser (`localStorage.userToken` on LAMB's page), and it expires.
"""

import argparse
import os

import httpx
from dotenv import load_dotenv

from core.mistakes.infra import prompts as mistakes
from core.quizzes.infra import prompts as quizzes
from core.shared.llm.infra.lamb.assistants import GENERAL
from core.shared.llm.infra.lamb.management import (
    AssistantManager,
    AssistantSpec,
    LambApiError,
    assistants,
    differences,
)
from core.tutoring.infra import prompts as tutoring
from settings import ROOT_DIR, Config

PREFIX = "calcul_"  # LAMB cuts long names without a word: keep them under 40 characters
STUDENT_MODEL = "gpt-5.6-luna"
GENERATION_MODEL = "gpt-5.6-sol"


def catalogue(student_model: str = STUDENT_MODEL, generation_model: str = GENERATION_MODEL) -> list[AssistantSpec]:
    """One assistant per system prompt, named after the activity and what it does, and the general one.

    A student waits for the first group. The others write or check content for a professor: rarely, long answers, and a
    larger model gets their format right more often and sooner."""
    for_students = {
        "tutor_diagnosis": tutoring.DIAGNOSIS_SYSTEM,
        "tutor_reply": tutoring.REPLY_SYSTEM,
        "tutor_guard": tutoring.GUARD_SYSTEM,
        "errades_grading": mistakes.GRADING_SYSTEM,
        "afirmacions_extraction": quizzes.EXTRACTION_SYSTEM,
        "afirmacions_grading": quizzes.GRADING_SYSTEM,
    }
    for_generation = {
        "errades_generation": mistakes.GENERATION_SYSTEM,
        "errades_generation_theory": mistakes.THEORY_GENERATION_SYSTEM,
        "errades_verification": mistakes.VERIFICATION_SYSTEM,
        "errades_verification_theory": mistakes.THEORY_VERIFICATION_SYSTEM,
        "errades_parts_resolution": mistakes.RESOLUTION_SYSTEM,
        "errades_parts_resolution_theory": mistakes.THEORY_RESOLUTION_SYSTEM,
        "errades_parts_check": mistakes.VERIFICATION_SYSTEM + mistakes.REACHES_RESULT,
        "errades_parts_check_theory": mistakes.THEORY_VERIFICATION_SYSTEM + mistakes.THEORY_REACHES_RESULT,
        "errades_parts_corruption": mistakes.PART_CORRUPTION_SYSTEM,
        "errades_parts_corruption_theory": mistakes.THEORY_PART_CORRUPTION_SYSTEM,
        "errades_parts_verification": mistakes.PART_VERIFICATION_SYSTEM,
        "errades_parts_judgement": mistakes.JUDGEMENT_SYSTEM,
        "afirmacions_generation": quizzes.GENERATION_SYSTEM,
        "afirmacions_solver": quizzes.SOLVER_SYSTEM,
        "afirmacions_audit": quizzes.AUDIT_SYSTEM,
    }
    return [
        AssistantSpec(GENERAL, "", generation_model, reads_images=True),
        AssistantSpec("tutor_transcription", tutoring.TRANSCRIPTION_SYSTEM, student_model, reads_images=True),
        *(AssistantSpec(name, prompt, student_model) for name, prompt in for_students.items()),
        # A student waits for this one, but the hints were only measured with the larger model (docs/troba-l-error.md).
        AssistantSpec("errades_hint", mistakes.HINT_SYSTEM, generation_model),
        *(AssistantSpec(name, prompt, generation_model) for name, prompt in for_generation.items()),
    ]


def run(manager: AssistantManager, specs: list[AssistantSpec], *, sync: bool) -> int:
    held = manager.held()
    if sync:
        for spec in specs:
            if changes := differences(spec, held.get(spec.name)):
                print(f"{spec.name}: {', '.join(changes)}")
                manager.save(spec, held.get(spec.name))
        held = manager.held()
    left = {spec.name: found for spec in specs if (found := differences(spec, held.get(spec.name)))}
    for name, found in left.items():
        print(f"DIFFERS {name}: {', '.join(found)}")
    if left:
        return 1
    print(f"LAMB_ASSISTANTS={assistants(specs, held)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("sync", "check"))
    parser.add_argument("--student-model", default=STUDENT_MODEL, help="what a student waits for (%(default)s)")
    parser.add_argument("--generation-model", default=GENERATION_MODEL, help="everything else (%(default)s)")
    args = parser.parse_args()
    load_dotenv(ROOT_DIR / ".env")
    url, token = Config().LAMB_BASE_URL, os.getenv("LAMB_SESSION_TOKEN")
    if not url or not token:
        parser.error("set LAMB_BASE_URL and LAMB_SESSION_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(base_url=url.removesuffix("/v1"), headers=headers, timeout=60) as http:
        try:
            return run(
                AssistantManager(http, PREFIX),
                catalogue(args.student_model, args.generation_model),
                sync=args.command == "sync",
            )
        except LambApiError as e:
            raise SystemExit(str(e)) from e


if __name__ == "__main__":
    raise SystemExit(main())
