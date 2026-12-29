from collections.abc import Sequence

from sqlalchemy import Column, Index, UniqueConstraint, func, or_, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql.expression import Exists
from sqlmodel import Field, SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.entities.mistake_grading import MistakeGrading, PartGrading
from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import MISTAKE_DOCUMENT_ADAPTER, MistakeDocument
from core.mistakes.domain.exceptions import (
    MistakeExerciseNotFoundException,
    MistakePartAlreadyGradedException,
    MistakeSessionAlreadyGradedException,
    MistakeSessionNotFoundException,
)
from core.mistakes.domain.repository import (
    AskedHintRepository,
    Availability,
    MistakeExerciseRepository,
    MistakeSessionRepository,
)
from core.mistakes.domain.values.asked_hint import AskedHint
from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.layout import Layout
from core.mistakes.domain.values.mistake_exercise_id import MistakeExerciseId
from core.mistakes.domain.values.mistake_practice import GradedMarks, MistakePractice
from core.mistakes.domain.values.mistake_work import MistakeSubmission, MistakeWork
from core.shared.domain.ids import ParticipantId, SessionId
from core.shared.domain.ownership import ReviewScope
from core.shared.domain.paging import PageRequest, Period
from core.shared.llm.client import Stage
from core.shared.llm_calls.infra.sqlmodel_repository import asked_for
from core.shared.storage.ownership import owner_check, owner_columns, stored_owner
from core.shared.storage.paging import page_of, within
from core.shared.storage.session_provider import ROWS_AT_ONCE, BaseSQLModelRepository, JsonColumn, with_session


class MistakeExerciseRecord(SQLModel, table=True):
    __tablename__ = "mistake_exercises"  # type: ignore[assignment]
    __table_args__ = (Index("ix_mistake_exercises_source", "source_id", "difficulty"),)

    id: str = Field(primary_key=True, max_length=16)
    source_kind: str = Field(max_length=16)
    source_id: str = Field(max_length=64)
    difficulty: str = Field(max_length=16)
    created_at: float
    data: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))  # the document, Catalan keys
    layout: str = Field(default="sencer", max_length=16, sa_column_kwargs={"server_default": "sencer"})


class MistakeSessionRecord(SQLModel, table=True):
    __tablename__ = "mistake_sessions"  # type: ignore[assignment]
    __table_args__ = (
        Index("ix_mistake_sessions_source_id", "source_id"),
        Index("ix_mistake_sessions_activity_id", "activity_id"),
        owner_check("mistake_sessions"),
    )

    id: str = Field(primary_key=True, max_length=64)
    source_kind: str = Field(max_length=16)
    source_id: str = Field(max_length=64)
    exercise_id: str = Field(max_length=16, foreign_key="mistake_exercises.id")
    difficulty: str = Field(max_length=16)
    created_at: float
    grading_started_at: float | None = None  # claim of a grading in progress (of the session, or of one part)
    layout: str = Field(default="sencer", max_length=16, sa_column_kwargs={"server_default": "sencer"})
    participant_id: str | None = Field(default=None, max_length=32)
    activity_id: str | None = Field(default=None, max_length=32)


class MistakeGradingRecord(SQLModel, table=True):
    __tablename__ = "mistake_gradings"  # type: ignore[assignment]

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(max_length=64, foreign_key="mistake_sessions.id", ondelete="CASCADE", unique=True)
    created_at: float
    annotations: list[dict[str, object]] = Field(sa_column=Column(JsonColumn, nullable=False))
    result: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))


class MistakePartGradingRecord(SQLModel, table=True):
    """The grading of one part of a per-parts session: once per (session, part)."""

    __tablename__ = "mistake_part_gradings"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("session_id", "part"),)

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(max_length=64, foreign_key="mistake_sessions.id", ondelete="CASCADE")
    part: int
    hint_used: bool
    created_at: float
    annotations: list[dict[str, object]] = Field(sa_column=Column(JsonColumn, nullable=False))
    result: dict[str, object] = Field(sa_column=Column(JsonColumn, nullable=False))  # the part's MistakeGrading


class MistakePartHintRecord(SQLModel, table=True):
    """A part of a per-parts session of which the student asked for a hint."""

    __tablename__ = "mistake_part_hints"  # type: ignore[assignment]

    session_id: str = Field(primary_key=True, max_length=64, foreign_key="mistake_sessions.id", ondelete="CASCADE")
    part: int = Field(primary_key=True)
    created_at: float


class MistakeAskedHintRecord(SQLModel, table=True):
    """Each hint of a per-parts session as the student got it, with the work they had then."""

    __tablename__ = "mistake_asked_hints"  # type: ignore[assignment]
    __table_args__ = (Index("ix_mistake_asked_hints_session_id", "session_id"),)

    id: int | None = Field(default=None, primary_key=True)
    session_id: str = Field(max_length=64, foreign_key="mistake_sessions.id", ondelete="CASCADE")
    part: int
    created_at: float
    marks: list[dict[str, object]] = Field(sa_column=Column(JsonColumn, nullable=False))
    message: str
    hint: str
    live: bool


def _work(
    record: MistakeSessionRecord,
    whole: MistakeGradingRecord | None,
    parts: list[MistakePartGradingRecord],
    hinted: list[int],
) -> MistakeWork:
    submissions = (
        [
            MistakeSubmission(
                part=None,
                annotations=[Annotation.model_validate(a) for a in whole.annotations],
                hint_used=False,
                grading=MistakeGrading.model_validate(whole.result),
                at=whole.created_at,
            )
        ]
        if whole
        else []
    )
    submissions += [
        MistakeSubmission(
            part=p.part,
            annotations=[Annotation.model_validate(a) for a in p.annotations],
            hint_used=p.hint_used,
            grading=MistakeGrading.model_validate(p.result),
            at=p.created_at,
        )
        for p in parts
    ]
    session = MistakeSession.model_validate(
        record.model_dump(exclude={"grading_started_at", "participant_id", "activity_id"})
        | {
            "owner": stored_owner(record.participant_id, record.activity_id),
            "grading": next((s.grading for s in submissions if s.part is None), None),
            "part_gradings": [
                PartGrading(part=s.part, hint_used=s.hint_used, grading=s.grading)
                for s in submissions
                if s.part is not None
            ],
            "hinted_parts": hinted,
        }
    )
    return MistakeWork(session=session, submissions=submissions)


class SQLModelMistakeExerciseRepository(MistakeExerciseRepository, BaseSQLModelRepository):
    @with_session
    async def save(self, db: AsyncSession, exercise: MistakeDocument) -> None:
        await db.merge(
            MistakeExerciseRecord(
                id=exercise.id,
                source_kind=exercise.source_kind,
                source_id=exercise.source_id,
                difficulty=exercise.difficulty,
                created_at=exercise.created_at,
                data=exercise.model_dump(mode="json"),
                layout=exercise.layout,
            )
        )

    @with_session
    async def get(self, db: AsyncSession, exercise_id: MistakeExerciseId) -> MistakeDocument:
        record = await db.get(MistakeExerciseRecord, exercise_id)
        if record is None:
            raise MistakeExerciseNotFoundException(exercise_id)
        return MISTAKE_DOCUMENT_ADAPTER.validate_python(record.data)

    @with_session
    async def of_source(
        self, db: AsyncSession, source_id: str, difficulty: Difficulty, layout: Layout = "sencer"
    ) -> list[MistakeDocument]:
        rows = await db.exec(
            select(MistakeExerciseRecord)
            .where(
                MistakeExerciseRecord.source_id == source_id,
                MistakeExerciseRecord.difficulty == difficulty,
                MistakeExerciseRecord.layout == layout,
            )
            .order_by(col(MistakeExerciseRecord.id))
        )
        return [MISTAKE_DOCUMENT_ADAPTER.validate_python(r.data) for r in rows]

    @with_session
    async def availability(self, db: AsyncSession, layout: Layout = "sencer") -> Availability:
        rows = await db.exec(
            select(MistakeExerciseRecord.source_id, MistakeExerciseRecord.difficulty, func.count())
            .where(MistakeExerciseRecord.layout == layout)
            .group_by(col(MistakeExerciseRecord.source_id), col(MistakeExerciseRecord.difficulty))
        )
        out: Availability = {}
        for source_id, difficulty, n in rows:
            out.setdefault(source_id, {})[difficulty] = n
        return out


class SQLModelMistakeSessionRepository(MistakeSessionRepository, BaseSQLModelRepository):
    @with_session
    async def add(self, db: AsyncSession, session: MistakeSession) -> None:
        db.add(
            MistakeSessionRecord(
                id=session.id,
                source_kind=session.source_kind,
                source_id=session.source_id,
                exercise_id=session.exercise_id,
                difficulty=session.difficulty,
                created_at=session.created_at,
                layout=session.layout,
                **owner_columns(session.owner),
            )
        )

    async def get(self, session_id: SessionId) -> MistakeSession:
        return (await self.work_of(session_id)).session

    @with_session
    async def work_of(self, db: AsyncSession, session_id: SessionId) -> MistakeWork:
        record = await db.get(MistakeSessionRecord, session_id)
        if record is None:
            raise MistakeSessionNotFoundException(session_id)
        [work] = await self._works(db, [record])
        return work

    @with_session
    async def work(self, db: AsyncSession, scope: ReviewScope, request: PageRequest) -> list[MistakeWork]:
        records = await db.exec(page_of(select(MistakeSessionRecord), MistakeSessionRecord, scope, request))
        return await self._works(db, records.all())

    @with_session
    async def practice(self, db: AsyncSession, scope: ReviewScope, period: Period) -> list[MistakePractice]:
        sessions = await db.exec(within(select(MistakeSessionRecord), MistakeSessionRecord, scope, period))
        practices = {
            s.id: MistakePractice(
                source_id=s.source_id,
                participant_id=ParticipantId(s.participant_id) if s.participant_id else None,
                opened_at=s.created_at,
                submissions=[],
            )
            for s in sessions
        }
        for table in (MistakeGradingRecord, MistakePartGradingRecord):
            gradings = select(table.session_id, table.result).join(
                MistakeSessionRecord, col(MistakeSessionRecord.id) == col(table.session_id)
            )
            query = within(gradings, MistakeSessionRecord, scope, period).order_by(col(table.id))
            async for session_id, result in await db.stream(query.execution_options(yield_per=ROWS_AT_ONCE)):
                if practice := practices.get(session_id):  # None: opened since the first query
                    practice.submissions.append(GradedMarks.of(MistakeGrading.model_validate(result)))
        return list(practices.values())

    async def _works(self, db: AsyncSession, records: Sequence[MistakeSessionRecord]) -> list[MistakeWork]:
        ids = [r.id for r in records]
        wholes = await db.exec(select(MistakeGradingRecord).where(col(MistakeGradingRecord.session_id).in_(ids)))
        whole_of = {g.session_id: g for g in wholes}
        parts_of: dict[str, list[MistakePartGradingRecord]] = {session_id: [] for session_id in ids}
        for part in await db.exec(
            select(MistakePartGradingRecord)
            .where(col(MistakePartGradingRecord.session_id).in_(ids))
            .order_by(col(MistakePartGradingRecord.part))
        ):
            parts_of[part.session_id].append(part)
        hints_of: dict[str, list[int]] = {session_id: [] for session_id in ids}
        for hint in await db.exec(
            select(MistakePartHintRecord)
            .where(col(MistakePartHintRecord.session_id).in_(ids))
            .order_by(col(MistakePartHintRecord.part))
        ):
            hints_of[hint.session_id].append(hint.part)
        return [_work(r, whole_of.get(r.id), parts_of[r.id], hints_of[r.id]) for r in records]

    async def _claim(
        self, db: AsyncSession, session_id: SessionId, now: float, stale_before: float, done: Exists
    ) -> bool:
        """Takes the session's claim unless `done` holds or a claim newer than `stale_before` does."""
        result = await db.exec(
            update(MistakeSessionRecord)  # type: ignore[call-overload]
            .where(
                col(MistakeSessionRecord.id) == session_id,
                or_(
                    col(MistakeSessionRecord.grading_started_at).is_(None),
                    col(MistakeSessionRecord.grading_started_at) < stale_before,
                ),
                ~done,
            )
            .values(grading_started_at=now)
        )
        return isinstance(result, CursorResult) and result.rowcount == 1

    @with_session
    async def claim_grading(self, db: AsyncSession, session_id: SessionId, now: float, stale_before: float) -> bool:
        graded = select(MistakeGradingRecord.id).where(MistakeGradingRecord.session_id == session_id).exists()
        return await self._claim(db, session_id, now, stale_before, graded)

    @with_session
    async def claim_part(
        self, db: AsyncSession, session_id: SessionId, part: int, now: float, stale_before: float
    ) -> bool:
        graded = (
            select(MistakePartGradingRecord.id)
            .where(MistakePartGradingRecord.session_id == session_id, MistakePartGradingRecord.part == part)
            .exists()
        )
        return await self._claim(db, session_id, now, stale_before, graded)

    @with_session
    async def release_grading(self, db: AsyncSession, session_id: SessionId, claimed_at: float) -> None:
        await db.exec(
            update(MistakeSessionRecord)  # type: ignore[call-overload]
            .where(
                col(MistakeSessionRecord.id) == session_id, col(MistakeSessionRecord.grading_started_at) == claimed_at
            )
            .values(grading_started_at=None)
        )

    @with_session
    async def save_grading(
        self,
        db: AsyncSession,
        session_id: SessionId,
        annotations: list[Annotation],
        grading: MistakeGrading,
        now: float,
    ) -> None:
        db.add(
            MistakeGradingRecord(
                session_id=session_id,
                created_at=now,
                annotations=[a.model_dump(mode="json") for a in annotations],
                result=grading.model_dump(mode="json"),
            )
        )
        try:
            await db.flush()
        except IntegrityError as e:
            # The one constraint a grading of an existing session can break: session_id is unique, so another
            # grading of it was stored first. Raising rolls this transaction back.
            raise MistakeSessionAlreadyGradedException(session_id) from e

    @with_session
    async def save_part_grading(
        self,
        db: AsyncSession,
        session_id: SessionId,
        annotations: list[Annotation],
        grading: PartGrading,
        now: float,
    ) -> None:
        db.add(
            MistakePartGradingRecord(
                session_id=session_id,
                part=grading.part,
                hint_used=grading.hint_used,
                created_at=now,
                annotations=[a.model_dump(mode="json") for a in annotations],
                result=grading.grading.model_dump(mode="json"),
            )
        )
        try:
            await db.flush()
        except IntegrityError as e:
            # (session_id, part) is unique: another grading of the part was stored first.
            raise MistakePartAlreadyGradedException(session_id, grading.part) from e

    @with_session
    async def add_hint(self, db: AsyncSession, session_id: SessionId, part: int, now: float) -> None:
        # Called under the session's claim: no other hint of the session is being recorded meanwhile.
        if await db.get(MistakePartHintRecord, (session_id, part)) is None:
            db.add(MistakePartHintRecord(session_id=session_id, part=part, created_at=now))

    @with_session
    async def generations_since(self, db: AsyncSession, participant_id: ParticipantId | None, since: float) -> int:
        # The calls of a generation are logged under the session that started it. One that opened a stored document, or
        # waited for the generation of another session, has none; a generation that failed left no session.
        query = select(func.count()).where(
            MistakeSessionRecord.participant_id == participant_id,
            MistakeSessionRecord.created_at >= since,
            asked_for(col(MistakeSessionRecord.id), Stage.MISTAKES_GENERATION),
        )
        return (await db.exec(query)).one()

    @with_session
    async def gradings_since(self, db: AsyncSession, participant_id: ParticipantId | None, since: float) -> int:
        gradings = 0
        for table in (MistakeGradingRecord, MistakePartGradingRecord):
            query = (
                select(func.count())
                .select_from(MistakeSessionRecord)
                .join(table, col(table.session_id) == col(MistakeSessionRecord.id))
                .where(MistakeSessionRecord.participant_id == participant_id, table.created_at >= since)
            )
            gradings += (await db.exec(query)).one()
        return gradings


class SQLModelAskedHintRepository(AskedHintRepository, BaseSQLModelRepository):
    @with_session
    async def add(self, db: AsyncSession, session_id: SessionId, hint: AskedHint) -> None:
        db.add(
            MistakeAskedHintRecord(
                session_id=session_id,
                part=hint.part,
                created_at=hint.at,
                marks=[m.model_dump(mode="json") for m in hint.marks],
                message=hint.message,
                hint=hint.text,
                live=hint.live,
            )
        )

    @with_session
    async def of_sessions(self, db: AsyncSession, session_ids: list[SessionId]) -> dict[SessionId, list[AskedHint]]:
        hints: dict[SessionId, list[AskedHint]] = {session_id: [] for session_id in session_ids}
        for r in await db.exec(
            select(MistakeAskedHintRecord)
            .where(col(MistakeAskedHintRecord.session_id).in_(session_ids))
            .order_by(col(MistakeAskedHintRecord.id))
        ):
            hints[SessionId(r.session_id)].append(
                AskedHint(
                    part=r.part,
                    marks=[Annotation.model_validate(m) for m in r.marks],
                    message=r.message,
                    text=r.hint,
                    live=r.live,
                    at=r.created_at,
                )
            )
        return hints

    @with_session
    async def live_since(self, db: AsyncSession, participant_id: ParticipantId | None, since: float) -> int:
        query = (
            select(func.count())
            .select_from(MistakeSessionRecord)
            .join(MistakeAskedHintRecord, col(MistakeAskedHintRecord.session_id) == col(MistakeSessionRecord.id))
            .where(
                MistakeSessionRecord.participant_id == participant_id,
                MistakeAskedHintRecord.created_at >= since,
                col(MistakeAskedHintRecord.live),
            )
        )
        return (await db.exec(query)).one()
