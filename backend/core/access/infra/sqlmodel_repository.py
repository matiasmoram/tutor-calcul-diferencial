from sqlalchemy import Index, UniqueConstraint, delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.entities.export_key import ExportKey
from core.access.domain.entities.participant import Participant
from core.access.domain.repository import (
    AccessRepository,
    ActivityRepository,
    ExportKeyRepository,
    LaunchNonceRepository,
    ParticipantRepository,
)
from core.shared.domain.ids import ActivityId
from core.shared.domain.ownership import SessionOwner
from core.shared.storage.session_provider import BaseSQLModelRepository, with_session


class ParticipantRecord(SQLModel, table=True):
    __tablename__ = "participants"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("platform", "platform_user_id"),)

    id: str = Field(primary_key=True, max_length=32)
    platform: str = Field(max_length=255)
    platform_user_id: str = Field(max_length=255)
    created_at: float


class ActivityRecord(SQLModel, table=True):
    __tablename__ = "activities"  # type: ignore[assignment]
    __table_args__ = (UniqueConstraint("platform", "resource_link_id"),)

    id: str = Field(primary_key=True, max_length=32)
    platform: str = Field(max_length=255)
    resource_link_id: str = Field(max_length=255)
    context_id: str = Field(max_length=255)
    title: str = Field(max_length=200)
    created_at: float


class AccessRecord(SQLModel, table=True):
    __tablename__ = "accesses"  # type: ignore[assignment]
    __table_args__ = (
        Index("ix_accesses_expires_at", "expires_at"),
        Index("ix_accesses_participant_id", "participant_id"),
        Index("ix_accesses_activity_id", "activity_id"),
    )

    token_digest: str = Field(primary_key=True, max_length=64)
    participant_id: str = Field(max_length=32, foreign_key="participants.id", ondelete="CASCADE")
    activity_id: str = Field(max_length=32, foreign_key="activities.id", ondelete="CASCADE")
    role: str = Field(max_length=16)
    created_at: float
    expires_at: float


class ExportKeyRecord(SQLModel, table=True):
    """One per participant and activity."""

    __tablename__ = "export_keys"  # type: ignore[assignment]
    __table_args__ = (Index("ix_export_keys_activity_id", "activity_id"),)

    participant_id: str = Field(primary_key=True, max_length=32, foreign_key="participants.id", ondelete="CASCADE")
    activity_id: str = Field(primary_key=True, max_length=32, foreign_key="activities.id", ondelete="CASCADE")
    token_digest: str = Field(max_length=64, unique=True)
    created_at: float
    expires_at: float


class LaunchNonceRecord(SQLModel, table=True):
    __tablename__ = "launch_nonces"  # type: ignore[assignment]
    __table_args__ = (Index("ix_launch_nonces_used_at", "used_at"),)

    nonce: str = Field(primary_key=True, max_length=255)
    used_at: float


async def _insert(db: AsyncSession, record: SQLModel) -> bool:
    """False, with the transaction still usable, if a unique constraint refuses the row."""
    try:
        async with db.begin_nested():
            db.add(record)
    except IntegrityError:
        return False
    return True


class SQLModelParticipantRepository(ParticipantRepository, BaseSQLModelRepository):
    @with_session
    async def known_as(self, db: AsyncSession, participant: Participant) -> Participant:
        known = await self._find(db, participant)
        if known is None and await _insert(db, ParticipantRecord(**participant.model_dump())):
            return participant
        return known or await self._stored(db, participant)

    async def _find(self, db: AsyncSession, participant: Participant) -> Participant | None:
        record = (
            await db.exec(
                select(ParticipantRecord).where(
                    ParticipantRecord.platform == participant.platform,
                    ParticipantRecord.platform_user_id == participant.platform_user_id,
                )
            )
        ).first()
        return Participant.model_validate(record.model_dump()) if record else None

    async def _stored(self, db: AsyncSession, participant: Participant) -> Participant:
        """The row of the launch that won the race."""
        found = await self._find(db, participant)
        assert found is not None
        return found


class SQLModelActivityRepository(ActivityRepository, BaseSQLModelRepository):
    @with_session
    async def known_as(self, db: AsyncSession, activity: Activity) -> Activity:
        record = await self._find(db, activity)
        if record is None:
            if await _insert(db, ActivityRecord(**activity.model_dump())):
                return activity
            record = await self._find(db, activity)  # the row of the launch that won the race
            assert record is not None
        record.title, record.context_id = activity.title, activity.context_id
        db.add(record)
        return Activity.model_validate(record.model_dump())

    async def _find(self, db: AsyncSession, activity: Activity) -> ActivityRecord | None:
        return (
            await db.exec(
                select(ActivityRecord).where(
                    ActivityRecord.platform == activity.platform,
                    ActivityRecord.resource_link_id == activity.resource_link_id,
                )
            )
        ).first()

    @with_session
    async def get(self, db: AsyncSession, activity_id: ActivityId) -> Activity | None:
        record = await db.get(ActivityRecord, activity_id)
        return Activity.model_validate(record.model_dump()) if record else None


class SQLModelAccessRepository(AccessRepository, BaseSQLModelRepository):
    @with_session
    async def add(self, db: AsyncSession, access: Access) -> None:
        db.add(AccessRecord(**access.model_dump()))

    @with_session
    async def find(self, db: AsyncSession, token_digest: str) -> Access | None:
        record = await db.get(AccessRecord, token_digest)
        return Access.model_validate(record.model_dump()) if record else None

    @with_session
    async def remove(self, db: AsyncSession, token_digest: str) -> None:
        await db.exec(delete(AccessRecord).where(col(AccessRecord.token_digest) == token_digest))  # type: ignore[call-overload]

    @with_session
    async def forget_ended(self, db: AsyncSession, now: float) -> None:
        await db.exec(delete(AccessRecord).where(col(AccessRecord.expires_at) <= now))  # type: ignore[call-overload]


class SQLModelLaunchNonceRepository(LaunchNonceRepository, BaseSQLModelRepository):
    @with_session
    async def use(self, db: AsyncSession, nonce: str, now: float, forget_before: float) -> bool:
        await db.exec(
            delete(LaunchNonceRecord).where(col(LaunchNonceRecord.used_at) < forget_before)  # type: ignore[call-overload]
        )
        return await _insert(db, LaunchNonceRecord(nonce=nonce, used_at=now))


class SQLModelExportKeyRepository(ExportKeyRepository, BaseSQLModelRepository):
    @with_session
    async def replace(self, db: AsyncSession, key: ExportKey) -> None:
        if await _insert(db, ExportKeyRecord(**key.model_dump())):
            return
        record = await db.get(ExportKeyRecord, (key.participant_id, key.activity_id))
        assert record is not None  # the insert was refused because it is there
        record.sqlmodel_update(key.model_dump())
        db.add(record)

    @with_session
    async def find(self, db: AsyncSession, token_digest: str) -> ExportKey | None:
        record = (await db.exec(select(ExportKeyRecord).where(ExportKeyRecord.token_digest == token_digest))).first()
        return ExportKey.model_validate(record.model_dump()) if record else None

    @with_session
    async def forget_ended(self, db: AsyncSession, now: float) -> None:
        await db.exec(delete(ExportKeyRecord).where(col(ExportKeyRecord.expires_at) <= now))  # type: ignore[call-overload]

    @with_session
    async def revoke(self, db: AsyncSession, holder: SessionOwner) -> None:
        record = await db.get(ExportKeyRecord, (holder.participant_id, holder.activity_id))
        if record is not None:
            await db.delete(record)
