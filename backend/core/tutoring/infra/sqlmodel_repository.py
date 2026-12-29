from loguru import logger
from pydantic import ValidationError
from sqlalchemy import Column, Index, func, or_, update
from sqlalchemy.engine import CursorResult
from sqlmodel import Field, SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from core.shared.domain.ids import ExerciseId, ParticipantId, SessionId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest, Period
from core.shared.storage.ownership import owner_check, owner_columns, stored_owner
from core.shared.storage.paging import page_of, within
from core.shared.storage.session_provider import BaseSQLModelRepository, JsonColumn, with_session
from core.tutoring.domain.entities.tutor_session import TutorSession
from core.tutoring.domain.entities.tutor_turn import TutorTurn
from core.tutoring.domain.exceptions import ConcurrentTurnException, TutorSessionNotFoundException
from core.tutoring.domain.repository import TutorSessionRepository
from core.tutoring.domain.values.chat_message import ChatMessage
from core.tutoring.domain.values.session_state import SessionState
from core.tutoring.domain.values.transcription import Transcription
from core.tutoring.domain.values.turn_trace import TurnTrace
from core.tutoring.domain.values.tutor_practice import TutorPractice
from core.tutoring.domain.values.tutoring_work import TutoringWork


class TutorSessionRecord(SQLModel, table=True):
    __tablename__ = "tutor_sessions"  # type: ignore[assignment]
    __table_args__ = (
        Index("ix_tutor_sessions_exercise_id", "exercise_id"),
        Index("ix_tutor_sessions_updated_at", "updated_at"),
        Index("ix_tutor_sessions_activity_id", "activity_id"),
        owner_check("tutor_sessions"),
    )

    id: str = Field(primary_key=True, max_length=64)
    exercise_id: str = Field(max_length=32)
    created_at: float
    updated_at: float
    closed: bool = False
    version: int = 0
    turn_started_at: float | None = None  # a turn in progress (see claim_turn)
    state: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))
    history: list[dict[str, object]] = Field(sa_column=Column(JsonColumn, nullable=False))
    participant_id: str | None = Field(default=None, max_length=32)
    activity_id: str | None = Field(default=None, max_length=32)


class TutorTurnRecord(SQLModel, table=True):
    __tablename__ = "tutor_turns"  # type: ignore[assignment]
    __table_args__ = (Index("ix_tutor_turns_session_id_number", "session_id", "number"),)

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(max_length=64, foreign_key="tutor_sessions.id", ondelete="CASCADE")
    number: int
    created_at: float
    origin: str = Field(default="text", max_length=16)
    student_text: str
    tutor_text: str
    # Copied out of the trace for querying.
    action: str | None = Field(default=None, max_length=32)
    step: str | None = Field(default=None, max_length=64)
    level: int | None = None
    fallback: bool = False
    latency_ms: int | None = None
    trace: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))


class TranscriptionRecord(SQLModel, table=True):
    __tablename__ = "transcriptions"  # type: ignore[assignment]
    __table_args__ = (Index("ix_transcriptions_session_id", "session_id"),)

    id: int | None = Field(default=None, primary_key=True)
    session_id: str | None = Field(default=None, max_length=64, foreign_key="tutor_sessions.id", ondelete="CASCADE")
    created_at: float
    result: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))


def _session(r: TutorSessionRecord) -> TutorSession:
    return TutorSession(
        id=SessionId(r.id),
        exercise_id=ExerciseId(r.exercise_id),
        history=[ChatMessage.model_validate(m) for m in r.history],
        state=SessionState.model_validate(r.state),
        version=r.version,
        created_at=r.created_at,
        updated_at=r.updated_at,
        owner=stored_owner(r.participant_id, r.activity_id),
    )


def _turn(r: TutorTurnRecord) -> TutorTurn:
    return TutorTurn(
        session_id=SessionId(r.session_id),
        number=r.number,
        created_at=r.created_at,
        origin="foto" if r.origin == "foto" else "text",
        student_text=r.student_text,
        tutor_text=r.tutor_text,
        trace=TurnTrace.model_validate(r.trace),
    )


def _turn_record(turn: TutorTurn) -> TutorTurnRecord:
    plan = turn.trace.plan
    return TutorTurnRecord(
        session_id=turn.session_id,
        number=turn.number,
        created_at=turn.created_at,
        origin=turn.origin,
        student_text=turn.student_text,
        tutor_text=turn.tutor_text,
        action=plan.action,
        step=plan.target_step,
        level=plan.hint_level,
        fallback=turn.trace.fallback,
        latency_ms=turn.trace.latency_ms,
        trace=turn.trace.model_dump(mode="json"),
    )


class SQLModelTutorSessionRepository(TutorSessionRepository, BaseSQLModelRepository):
    @with_session
    async def add(self, db: AsyncSession, session: TutorSession) -> None:
        db.add(
            TutorSessionRecord(
                id=session.id,
                exercise_id=session.exercise_id,
                created_at=session.created_at,
                updated_at=session.updated_at,
                closed=session.closed,
                version=session.version,
                state=session.state.model_dump(mode="json"),
                history=[m.model_dump(mode="json") for m in session.history],
                **owner_columns(session.owner),
            )
        )

    @with_session
    async def get(self, db: AsyncSession, session_id: SessionId) -> TutorSession:
        record = await db.get(TutorSessionRecord, session_id)
        if record is None:
            raise TutorSessionNotFoundException(session_id)
        return _session(record)

    @with_session
    async def claim_turn(self, db: AsyncSession, session_id: SessionId, now: float, stale_before: float) -> bool:
        result = await db.exec(
            update(TutorSessionRecord)  # type: ignore[call-overload]
            .where(col(TutorSessionRecord.id) == session_id)
            .where(
                or_(
                    col(TutorSessionRecord.turn_started_at).is_(None),
                    col(TutorSessionRecord.turn_started_at) < stale_before,
                )
            )
            .values(turn_started_at=now)
        )
        if isinstance(result, CursorResult) and result.rowcount == 1:
            return True
        if await db.get(TutorSessionRecord, session_id) is None:
            raise TutorSessionNotFoundException(session_id)
        return False

    @with_session
    async def is_answering(self, db: AsyncSession, session_id: SessionId, stale_before: float) -> bool:
        record = await db.get(TutorSessionRecord, session_id)
        return record is not None and record.turn_started_at is not None and record.turn_started_at >= stale_before

    @with_session
    async def release_turn(self, db: AsyncSession, session_id: SessionId, claimed_at: float) -> None:
        await db.exec(
            update(TutorSessionRecord)  # type: ignore[call-overload]
            .where(col(TutorSessionRecord.id) == session_id)
            .where(col(TutorSessionRecord.turn_started_at) == claimed_at)
            .values(turn_started_at=None)
        )

    @with_session
    async def save_turn(
        self, db: AsyncSession, session: TutorSession, turn: TutorTurn, claimed_at: float
    ) -> TutorSession:
        result = await db.exec(
            update(TutorSessionRecord)  # type: ignore[call-overload]
            .where(col(TutorSessionRecord.id) == session.id)
            .where(col(TutorSessionRecord.version) == session.version)
            .where(col(TutorSessionRecord.turn_started_at) == claimed_at)
            .values(
                state=session.state.model_dump(mode="json"),
                history=[m.model_dump(mode="json") for m in session.history],
                closed=session.closed,
                updated_at=session.updated_at,
                version=session.version + 1,
                turn_started_at=None,
            )
        )
        if not isinstance(result, CursorResult) or result.rowcount != 1:
            raise ConcurrentTurnException(session.id)
        db.add(_turn_record(turn))
        return session.model_copy(update={"version": session.version + 1})

    @with_session
    async def turns(self, db: AsyncSession, session_id: SessionId) -> list[TutorTurn]:
        rows = await db.exec(
            select(TutorTurnRecord)
            .where(TutorTurnRecord.session_id == session_id)
            .order_by(col(TutorTurnRecord.number), col(TutorTurnRecord.id))
        )
        return [_turn(r) for r in rows]

    @with_session
    async def recent_with_turns(
        self, db: AsyncSession, scope: ReviewScope, limit: int
    ) -> list[tuple[TutorSession, list[TutorTurn]]]:
        query = select(TutorSessionRecord).order_by(col(TutorSessionRecord.updated_at).desc()).limit(limit)
        if scope.activity_id is not None:
            query = query.where(TutorSessionRecord.activity_id == scope.activity_id)
        sessions = (await db.exec(query)).all()
        turns = await self._turns_of(db, [s.id for s in sessions])
        return [(_session(s), turns[s.id]) for s in sessions]

    @with_session
    async def work(self, db: AsyncSession, scope: ReviewScope, request: PageRequest) -> list[TutoringWork]:
        sessions = (await db.exec(page_of(select(TutorSessionRecord), TutorSessionRecord, scope, request))).all()
        rows = await db.exec(
            select(TutorTurnRecord)
            .where(col(TutorTurnRecord.session_id).in_([s.id for s in sessions]))
            .order_by(col(TutorTurnRecord.number), col(TutorTurnRecord.id))
        )
        turns: dict[str, list[TutorTurn]] = {s.id: [] for s in sessions}
        unreadable: dict[str, int] = dict.fromkeys(turns, 0)
        for r in rows:
            try:
                turns[r.session_id].append(_turn(r))
            except ValidationError:
                logger.error("export: turn {} of session {} does not read: left out", r.number, r.session_id)
                unreadable[r.session_id] += 1
        return [
            TutoringWork(session=_session(s), turns=turns[s.id], unreadable_turns=unreadable[s.id]) for s in sessions
        ]

    @with_session
    async def practice(self, db: AsyncSession, scope: ReviewScope, period: Period) -> list[TutorPractice]:
        columns = select(
            TutorSessionRecord.exercise_id,
            TutorSessionRecord.participant_id,
            TutorSessionRecord.created_at,
            TutorSessionRecord.state,
        )
        rows = await db.exec(within(columns, TutorSessionRecord, scope, period))
        return [
            TutorPractice(
                exercise_id=ExerciseId(exercise_id),
                participant_id=ParticipantId(participant_id) if participant_id else None,
                opened_at=opened_at,
                state=SessionState.model_validate(state),
            )
            for exercise_id, participant_id, opened_at, state in rows
        ]

    async def _turns_of(self, db: AsyncSession, session_ids: list[str]) -> dict[str, list[TutorTurn]]:
        """The turns of each session, in order."""
        by_session: dict[str, list[TutorTurn]] = {session_id: [] for session_id in session_ids}
        if by_session:
            rows = await db.exec(
                select(TutorTurnRecord)
                .where(col(TutorTurnRecord.session_id).in_(session_ids))
                .order_by(col(TutorTurnRecord.number), col(TutorTurnRecord.id))
            )
            for r in rows:
                by_session[r.session_id].append(_turn(r))
        return by_session

    @with_session
    async def add_transcription(
        self, db: AsyncSession, session_id: SessionId, transcription: Transcription, created_at: float
    ) -> None:
        db.add(
            TranscriptionRecord(
                session_id=session_id, created_at=created_at, result=transcription.model_dump(mode="json")
            )
        )

    @with_session
    async def answers_since(self, db: AsyncSession, participant_id: ParticipantId | None, since: float) -> int:
        # A session holds its whole conversation, so reading them all to find the participant's is slow. The sessions
        # with a turn since then are found by an index; a photo leaves no mark on its session, but photos are few.
        turns = (
            select(func.count())
            .select_from(TutorSessionRecord)
            .join(TutorTurnRecord, col(TutorTurnRecord.session_id) == col(TutorSessionRecord.id))
            .where(
                TutorSessionRecord.participant_id == participant_id,
                TutorSessionRecord.updated_at >= since,
                TutorTurnRecord.created_at >= since,
            )
        )
        theirs = select(TutorSessionRecord.id).where(
            TutorSessionRecord.id == TranscriptionRecord.session_id, TutorSessionRecord.participant_id == participant_id
        )
        photos = select(func.count()).where(TranscriptionRecord.created_at >= since, theirs.exists())
        return (await db.exec(turns)).one() + (await db.exec(photos)).one()
