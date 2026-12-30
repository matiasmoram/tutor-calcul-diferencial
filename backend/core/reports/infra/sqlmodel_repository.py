from sqlalchemy import Index
from sqlmodel import Field, SQLModel, col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from core.reports.domain.entities.report import Report, ReportStatus
from core.reports.domain.exceptions import ReportNotFoundException
from core.reports.domain.repository import ReportRepository
from core.reports.domain.values.report_id import ReportId
from core.shared.domain.ids import ActivityId, ParticipantId
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.storage.session_provider import BaseSQLModelRepository, with_session


class ReportRecord(SQLModel, table=True):
    __tablename__ = "reports"  # type: ignore[assignment]
    __table_args__ = (Index("ix_reports_created_at", "created_at"), Index("ix_reports_activity_id", "activity_id"))

    id: str = Field(primary_key=True, max_length=32)
    created_at: float
    participant_id: str | None = Field(default=None, max_length=32)
    activity_id: str | None = Field(default=None, max_length=32)
    role: str = Field(max_length=16)
    mode: str = Field(max_length=32)
    session_id: str | None = Field(default=None, max_length=64)
    location: str = Field(default="", max_length=120)
    shown: str = ""
    comment: str
    page: str = Field(default="", max_length=300)
    status: str = Field(default="obert", max_length=16)
    note: str = ""
    resolved_at: float | None = None


def _record(report: Report) -> ReportRecord:
    owner = report.reporter
    return ReportRecord(
        id=report.id,
        created_at=report.created_at,
        participant_id=owner.participant_id if owner else None,
        activity_id=owner.activity_id if owner else None,
        role=report.role,
        mode=report.mode,
        session_id=report.session_id,
        location=report.where,
        shown=report.shown,
        comment=report.comment,
        page=report.page,
        status=report.status,
        note=report.note,
        resolved_at=report.resolved_at,
    )


def _entity(r: ReportRecord) -> Report:
    owner = (
        SessionOwner(participant_id=ParticipantId(r.participant_id), activity_id=ActivityId(r.activity_id))
        if r.participant_id and r.activity_id
        else None
    )
    return Report.model_validate(
        {
            "id": r.id, "created_at": r.created_at, "reporter": owner, "role": r.role, "mode": r.mode,
            "session_id": r.session_id, "where": r.location, "shown": r.shown, "comment": r.comment, "page": r.page,
            "status": r.status, "note": r.note, "resolved_at": r.resolved_at,
        }
    )  # fmt: skip


class SQLModelReportRepository(ReportRepository, BaseSQLModelRepository):
    @with_session
    async def add(self, session: AsyncSession, report: Report) -> None:
        session.add(_record(report))

    @with_session
    async def get(self, session: AsyncSession, report_id: ReportId) -> Report:
        record = await session.get(ReportRecord, str(report_id))
        if record is None:
            raise ReportNotFoundException(report_id)
        return _entity(record)

    @with_session
    async def save(self, session: AsyncSession, report: Report) -> None:
        await session.merge(_record(report))

    @with_session
    async def of_scope(
        self, session: AsyncSession, scope: ReviewScope, status: ReportStatus | None, limit: int
    ) -> list[Report]:
        query = select(ReportRecord)
        if scope.activity_id is not None:
            query = query.where(ReportRecord.activity_id == scope.activity_id)
        if status is not None:
            query = query.where(ReportRecord.status == status)
        rows = await session.exec(query.order_by(col(ReportRecord.created_at).desc()).limit(limit))
        return [_entity(r) for r in rows]
