import asyncio
from contextlib import AbstractAsyncContextManager, AsyncExitStack, nullcontext

from loguru import logger
from pydantic import BaseModel

from core.mistakes.application.part_annotations_grader import GRADING_CLAIM_TIMEOUT_S, parted_session
from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.exceptions import (
    GradingInProgressException,
    HintUnavailableException,
    MistakePartAlreadyGradedException,
    MistakePartOutOfOrderException,
    NoHintsLeftException,
)
from core.mistakes.domain.ports import HintWriter
from core.mistakes.domain.repository import AskedHintRepository, MistakeExerciseRepository, MistakeSessionRepository
from core.mistakes.domain.services.grading import check_annotations, locate_annotations
from core.mistakes.domain.services.hint_guard import draft_problems, hint_problems
from core.mistakes.domain.services.hint_situation import read_situation
from core.mistakes.domain.services.shown_hints import shown_hints
from core.mistakes.domain.values.asked_hint import MAX_HINTS, AskedHint
from core.mistakes.domain.values.hint_brief import HintBrief, RejectedHint
from core.shared.domain.clock import Clock
from core.shared.domain.exceptions import DomainException
from core.shared.domain.ids import SessionId
from core.shared.domain.ownership import SessionOwner
from core.shared.llm.call_scope import call_scope
from core.shared.llm.client import LLMError

HINT_DEADLINE_S = 20.0  # every draft included: past it the student gets the stored hint
MAX_DRAFTS = 3


class PartHintGiverInput(BaseModel):
    session_id: SessionId
    part: int
    marks: list[Annotation] = []  # as they are now, not submitted
    message: str = ""
    requester: SessionOwner | None = None


class PartHintGiver:
    """Gives a student a hint on the part under review, written for what they have marked and written so far. The model
    writes it and code checks it. When there is none to show in time, the student gets the document's stored hint.

    A part has MAX_HINTS hints, and the first one makes it score x HINT_FACTOR. The session's claim is held meanwhile, so
    a hint never lands under a running grading. `use` is held by a live hint, until it is stored: when it refuses, the
    student's day is spent and no model is called. Where the hints are not kept, neither limit could be: a part has the
    stored hint and no other."""

    def __init__(
        self,
        sessions: MistakeSessionRepository,
        exercises: MistakeExerciseRepository,
        hints: AskedHintRepository,
        writer: HintWriter,
        clock: Clock,
        use: AbstractAsyncContextManager[None] | None = None,
    ) -> None:
        self._sessions = sessions
        self._exercises = exercises
        self._hints = hints
        self._writer = writer
        self._clock = clock
        self._use = use or nullcontext()

    async def give(self, asked: PartHintGiverInput) -> list[AskedHint]:
        """Every hint of the part, the new one last: the student may have missed the earlier ones."""
        check_annotations(asked.marks)
        session_id, part = asked.session_id, asked.part
        session, document = await parted_session(self._sessions, self._exercises, session_id, part, asked.requester)
        if session.part_grading(part) is not None:
            raise MistakePartAlreadyGradedException(session_id, part)
        if session.next_part(document.flawed_parts) != part:
            raise MistakePartOutOfOrderException(part)
        claimed_at = self._clock.now()
        if not await self._sessions.claim_part(session_id, part, claimed_at, claimed_at - GRADING_CLAIM_TIMEOUT_S):
            raise GradingInProgressException()
        try:
            session = await self._sessions.get(session_id)  # with every hint recorded before the claim
            brief = await self._brief(session, document, asked)
            return [*brief.earlier, await self._give(brief, asked)]
        finally:
            await self._sessions.release_grading(session_id, claimed_at)

    async def _brief(
        self, session: MistakeSession, document: PartedMistakeExercise, asked: PartHintGiverInput
    ) -> HintBrief:
        earlier = shown_hints(session, document, await self._hints.of_session(session.id)).get(asked.part, [])
        if len(earlier) >= (MAX_HINTS if self._hints.kept else 1):
            raise NoHintsLeftException()
        view = document.view(asked.part)
        [mistake] = view.mistakes
        marks = locate_annotations(view, asked.marks)
        brief = HintBrief(
            view=view,
            mistake=mistake,
            situation=read_situation(marks, mistake),
            marks=marks,
            message=asked.message.strip(),
            earlier=earlier,
        )
        return brief.model_copy(update={"stored_is_safe": not hint_problems(mistake.hint, brief)})

    async def _give(self, brief: HintBrief, asked: PartHintGiverInput) -> AskedHint:
        async with AsyncExitStack() as held:
            refusal: DomainException | None = None
            live: str | None = None
            if self._hints.kept:
                try:
                    await held.enter_async_context(self._use)
                except DomainException as e:
                    refusal = e
                else:
                    live = await self._live(brief, asked.session_id)
            stored = brief.mistake.hint
            if live is None and any(h.text == stored for h in brief.earlier):
                raise refusal or HintUnavailableException()
            hint = AskedHint(
                part=asked.part,
                marks=asked.marks,
                message=brief.message,
                text=live or stored,
                live=live is not None,
                at=self._clock.now(),
            )
            await self._sessions.add_hint(asked.session_id, asked.part, hint.at)
            await self._hints.add(asked.session_id, hint)
            return hint

    async def _live(self, brief: HintBrief, session_id: SessionId) -> str | None:
        rejected: RejectedHint | None = None
        try:
            with call_scope(session_id):
                async with asyncio.timeout(HINT_DEADLINE_S):
                    for _ in range(MAX_DRAFTS):
                        draft = await self._writer.write(brief, rejected)
                        problems = draft_problems(draft, brief)
                        if not problems:
                            return draft.text
                        rejected = RejectedHint(text=draft.text, problems=problems)
                        logger.info("hint draft rejected: {}", "; ".join(problems))
        except (LLMError, TimeoutError) as e:
            logger.warning("no live hint: {}: {}", type(e).__name__, e)
        return None
