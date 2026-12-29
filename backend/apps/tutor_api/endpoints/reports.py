"""Flags ("avisos"): anyone may flag something the models produced as wrong, with why; professors read their
activity's, and whoever runs the tool reads every one and the model calls behind it."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from apps.tutor_api.dependencies import (
    get_session_provider,
    get_viewer,
    rate_limited,
    review_scope,
    runs_the_tool,
    session_owner,
)
from apps.tutor_api.schemas.reports import (
    ModelCallResponse,
    ReportFiledResponse,
    ReportRequest,
    ReportResponse,
    ReportStatusRequest,
)
from core.access.domain.exceptions import ProfessorsOnlyException
from core.access.domain.values.viewer import Viewer
from core.reports.application.report_browser import ReportBrowser
from core.reports.application.report_filer import ReportFiler
from core.reports.domain.entities.report import ReporterRole, ReportStatus
from core.reports.domain.exceptions import ReportNotFoundException
from core.reports.domain.values.report_id import ReportId
from core.reports.infra.sqlmodel_repository import SQLModelReportRepository
from core.shared.domain.clock import SystemClock
from core.shared.domain.ownership import ReviewScope, SessionOwner
from core.shared.llm_calls.infra.sqlmodel_repository import SQLModelLLMCallRepository
from core.shared.storage.session_provider import SQLModelSessionProvider

router = APIRouter()
MAX_CALLS = 500


def _get_filer(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ReportFiler:
    return ReportFiler(SQLModelReportRepository(sessions), SystemClock())


def _get_browser(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ReportBrowser:
    return ReportBrowser(SQLModelReportRepository(sessions), SystemClock())


def _role(viewer: Viewer) -> ReporterRole:
    if viewer.operator:
        return "operador"
    if viewer.access is None:
        return "anonim"
    return "professor" if viewer.access.is_professor else "alumne"


@router.post("/api/avisos", dependencies=[Depends(rate_limited)])
async def file_report(
    body: ReportRequest,
    viewer: Viewer = Depends(get_viewer),
    owner: SessionOwner | None = Depends(session_owner),
    filer: ReportFiler = Depends(_get_filer),
) -> ReportFiledResponse:
    report = await filer.file(body.to_domain(), owner, _role(viewer))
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
    browser: ReportBrowser = Depends(_get_browser),
) -> ReportResponse:
    status: ReportStatus = body.estat
    return ReportResponse.from_entity(await browser.set_status(_report_id(report_id), scope, status, body.nota))


@router.get("/api/professor/crides/{session_id}")
async def session_calls(
    session_id: str,
    operator: bool = Depends(runs_the_tool),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
) -> list[ModelCallResponse]:
    """Every model call of a session, failed ones too, newest first: for whoever runs the tool, to debug. The calls
    carry the solutions in their answers, and the prompts when TUTOR_LOG_PROMPTS=1."""
    if not operator:
        raise ProfessorsOnlyException()
    calls = await SQLModelLLMCallRepository(sessions).of_session(session_id[:64], MAX_CALLS)
    return [ModelCallResponse.from_entity(c) for c in calls]


def _report_id(raw: str) -> ReportId:
    try:
        return ReportId(raw)
    except ValueError:
        raise ReportNotFoundException(raw) from None
