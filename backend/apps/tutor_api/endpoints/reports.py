"""Flags ("avisos"): anyone may flag something the models produced as wrong, with why; professors read their
activity's, and whoever runs the tool reads every one and the model calls behind it."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from apps.tutor_api.dependencies import (
    get_session_provider,
    get_viewer,
    rate_limited,
    review_scope,
    session_owner,
)
from apps.tutor_api.schemas.reports import (
    ModelCallResponse,
    ReportFiledResponse,
    ReportRequest,
    ReportResponse,
    ReportStatusRequest,
)
from core.access.domain.values.viewer import Viewer
from core.reports.application.report_browser import ReportBrowser
from core.reports.application.report_filer import ReportFiler
from core.reports.application.report_status_setter import ReportStatusSetter
from core.reports.application.session_calls_reader import SessionCallsReader
from core.reports.domain.entities.report import ReportStatus
from core.reports.domain.exceptions import ReportNotFoundException
from core.reports.domain.values.report_id import ReportId
from core.reports.infra.sqlmodel_repository import SQLModelReportRepository
from core.shared.domain.clock import SystemClock
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.llm_calls.infra.sqlmodel_repository import SQLModelLLMCallRepository
from core.shared.storage.session_provider import SQLModelSessionProvider

router = APIRouter()


def _get_filer(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ReportFiler:
    return ReportFiler(SQLModelReportRepository(sessions), SystemClock())


def _get_browser(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ReportBrowser:
    return ReportBrowser(SQLModelReportRepository(sessions))


def _get_status_setter(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ReportStatusSetter:
    return ReportStatusSetter(SQLModelReportRepository(sessions), SystemClock())


def _get_calls_reader(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> SessionCallsReader:
    return SessionCallsReader(SQLModelLLMCallRepository(sessions))


@router.post("/api/avisos", dependencies=[Depends(rate_limited)])
async def file_report(
    body: ReportRequest,
    viewer: Viewer = Depends(get_viewer),
    owner: SessionOwner | None = Depends(session_owner),
    filer: ReportFiler = Depends(_get_filer),
) -> ReportFiledResponse:
    report = await filer.file(body.to_domain(), viewer, owner)
    return ReportFiledResponse(id=report.id)


@router.get("/api/professor/avisos")
async def list_reports(
    estat: Literal["obert", "resolt"] | None = Query(default=None),
    scope: ReviewScope = Depends(review_scope),
    browser: ReportBrowser = Depends(_get_browser),
) -> list[ReportResponse]:
    return [ReportResponse.from_entity(r) for r in await browser.list_reports(scope, estat)]


@router.post("/api/professor/avisos/{report_id}/estat")
async def set_report_status(
    report_id: str,
    body: ReportStatusRequest,
    scope: ReviewScope = Depends(review_scope),
    setter: ReportStatusSetter = Depends(_get_status_setter),
) -> ReportResponse:
    status: ReportStatus = body.estat
    return ReportResponse.from_entity(await setter.set_status(_report_id(report_id), scope, status, body.nota))


@router.get("/api/professor/crides/{session_id}")
async def session_calls(
    session_id: str,
    viewer: Viewer = Depends(get_viewer),
    reader: SessionCallsReader = Depends(_get_calls_reader),
) -> list[ModelCallResponse]:
    """Every model call of a session, for whoever runs the tool (`SessionCallsReader`)."""
    return [ModelCallResponse.from_entity(c) for c in await reader.read(viewer, session_id)]


def _report_id(raw: str) -> ReportId:
    try:
        return ReportId(raw)
    except ValueError:
        raise ReportNotFoundException(raw) from None
