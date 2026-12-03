"""The entrance from a learning platform (LTI 1.1), the way out, and the keys of the professors who entered."""

import secrets
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from loguru import logger

from apps.tutor_api.dependencies import entered_activity, entered_professor, get_config, get_session_provider
from apps.tutor_api.schemas.access import ExportKeyResponse
from core.access.application.access_ender import AccessEnder
from core.access.application.access_resolver import EnteredActivity
from core.access.application.export_key_issuer import ExportKeyIssuer
from core.access.application.launch_receiver import LaunchReceiver
from core.access.domain.exceptions import LaunchRejectedException
from core.access.domain.values.launch_request import LaunchRequest
from core.access.infra.oauth1_launch_authenticator import OAuth1LaunchAuthenticator
from core.access.infra.sqlmodel_repository import (
    SQLModelAccessRepository,
    SQLModelActivityRepository,
    SQLModelExportKeyRepository,
    SQLModelLaunchNonceRepository,
    SQLModelParticipantRepository,
)
from core.shared.domain.clock import SystemClock
from core.shared.storage.session_provider import SQLModelSessionProvider
from settings import Config

router = APIRouter()

MAX_FIELDS = 200  # a platform sends about 40
# Keeps the token where the app reads it and opens the app. Never in an address: it would stay in the history, and a
# link with someone else's token would make the reader work as that person. The token is URL-safe text (AccessToken).
ENTRANCE_PAGE = """<!doctype html>
<html lang="ca"><head><meta charset="utf-8"><title>Tutor socràtic</title></head>
<body><p id="m">Obrint el tutor…</p>
<noscript>El tutor necessita JavaScript.</noscript>
<script nonce="{nonce}">
try {{ sessionStorage.setItem("tokenEntrada", "{token}"); location.replace("/#/"); }}
catch {{ document.getElementById("m").textContent = "El navegador no deixa desar la sessió aquí. Obre l'activitat en una finestra nova."; }}
</script></body></html>
"""
REJECTED_PAGE = """<!doctype html>
<html lang="ca"><head><meta charset="utf-8"><title>Accés no verificat</title></head>
<body><h1>No s'ha pogut verificar l'accés</h1>
<p>Torna a obrir l'activitat des d'Atenea. Si continua passant, avisa el professorat de l'assignatura.</p></body></html>
"""


def _get_receiver(
    config: Config = Depends(get_config), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> LaunchReceiver:
    if not (config.launch_url and config.LTI_CONSUMER_KEY):
        raise HTTPException(404)
    return LaunchReceiver(
        OAuth1LaunchAuthenticator(config.LTI_CONSUMER_KEY, config.lti_secrets),
        SQLModelParticipantRepository(sessions),
        SQLModelActivityRepository(sessions),
        SQLModelAccessRepository(sessions),
        SQLModelLaunchNonceRepository(sessions),
        SQLModelExportKeyRepository(sessions),
        SystemClock(),
    )


def _get_key_issuer(sessions: SQLModelSessionProvider = Depends(get_session_provider)) -> ExportKeyIssuer:
    return ExportKeyIssuer(SQLModelExportKeyRepository(sessions), SystemClock())


@router.post("/lti/launch", include_in_schema=False)
async def launch(
    request: Request, receiver: LaunchReceiver = Depends(_get_receiver), config: Config = Depends(get_config)
) -> Response:
    """A signed form post from the platform, in the student's browser. It answers with a page of this origin that keeps
    the access token for the tab: unlike a cookie it works inside a frame and no other site can send it."""
    try:
        granted = await receiver.receive(await _launch_request(request, config))
    except LaunchRejectedException as e:
        logger.warning("LTI launch rejected: {}", e.reason)
        return HTMLResponse(REJECTED_PAGE, status_code=e.error_code)
    logger.info("LTI launch: activity {} as {}", granted.access.activity_id, granted.access.role)
    nonce = secrets.token_urlsafe(16)
    return HTMLResponse(
        ENTRANCE_PAGE.format(nonce=nonce, token=granted.token),
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": f"default-src 'none'; script-src 'nonce-{nonce}'",
            "Referrer-Policy": "no-referrer",
        },
    )


@router.delete("/api/acces", status_code=204)
async def leave(
    entered: EnteredActivity | None = Depends(entered_activity),
    sessions: SQLModelSessionProvider = Depends(get_session_provider),
) -> None:
    if entered is not None:
        await AccessEnder(SQLModelAccessRepository(sessions)).end(entered.access)


async def _launch_request(request: Request, config: Config) -> LaunchRequest:
    """Every field as sent, in order and blanks included, and the public URL (not the one a reverse proxy calls us
    by): the platform signed all of it."""
    try:
        body = (await request.body()).decode("utf-8")
        fields = parse_qsl(body, keep_blank_values=True, errors="strict", max_num_fields=MAX_FIELDS)
    except ValueError:
        raise LaunchRejectedException("the body is no form") from None
    return LaunchRequest(url=config.launch_url or "", fields=fields)


@router.post("/api/professor/clau")
async def issue_key(
    response: Response,
    professor: EnteredActivity = Depends(entered_professor),
    issuer: ExportKeyIssuer = Depends(_get_key_issuer),
) -> ExportKeyResponse:
    """A key for the professor's program (scripts/tutor_cli.py) to read the record of this activity. It replaces the
    previous one."""
    issued = await issuer.issue(professor.access)
    response.headers["Cache-Control"] = "no-store"
    return ExportKeyResponse.from_entity(issued)


@router.delete("/api/professor/clau", status_code=204)
async def revoke_key(
    professor: EnteredActivity = Depends(entered_professor), issuer: ExportKeyIssuer = Depends(_get_key_issuer)
) -> None:
    await issuer.revoke(professor.access)
