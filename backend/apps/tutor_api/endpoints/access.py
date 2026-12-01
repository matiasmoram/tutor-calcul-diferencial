"""The entrance from a learning platform (LTI 1.1)."""

from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from loguru import logger

from apps.tutor_api.dependencies import get_config, get_session_provider
from core.access.application.launch_receiver import LaunchReceiver
from core.access.domain.exceptions import LaunchRejectedException
from core.access.domain.values.launch_request import LaunchRequest
from core.access.infra.oauth1_launch_authenticator import OAuth1LaunchAuthenticator
from core.access.infra.sqlmodel_repository import (
    SQLModelAccessRepository,
    SQLModelActivityRepository,
    SQLModelLaunchNonceRepository,
    SQLModelParticipantRepository,
)
from core.shared.domain.clock import SystemClock
from core.shared.storage.session_provider import SQLModelSessionProvider
from settings import Config

router = APIRouter()

MAX_FIELDS = 200  # a platform sends about 40
REJECTED_PAGE = """<!doctype html>
<html lang="ca"><head><meta charset="utf-8"><title>Accés no verificat</title></head>
<body><h1>No s'ha pogut verificar l'accés</h1>
<p>Torna a obrir l'activitat des d'Atenea. Si continua passant, avisa el professorat de l'assignatura.</p></body></html>
"""


def _get_receiver(
    config: Config = Depends(get_config), sessions: SQLModelSessionProvider = Depends(get_session_provider)
) -> LaunchReceiver:
    if not (config.launch_url and config.LTI_CONSUMER_KEY and config.LTI_SECRET):
        raise HTTPException(404)
    return LaunchReceiver(
        OAuth1LaunchAuthenticator(config.LTI_CONSUMER_KEY, config.LTI_SECRET),
        SQLModelParticipantRepository(sessions),
        SQLModelActivityRepository(sessions),
        SQLModelAccessRepository(sessions),
        SQLModelLaunchNonceRepository(sessions),
        SystemClock(),
    )


@router.post("/lti/launch", include_in_schema=False)
async def launch(
    request: Request, receiver: LaunchReceiver = Depends(_get_receiver), config: Config = Depends(get_config)
) -> Response:
    """A signed form post from the platform, in the student's browser. The access token goes back in the URL fragment,
    which browsers keep to themselves: unlike a cookie it works inside a frame and cannot be sent by another site, and
    unlike a query parameter it reaches no access log."""
    try:
        granted = await receiver.receive(await _launch_request(request, config))
    except LaunchRejectedException as e:
        logger.warning("LTI launch rejected: {}", e.reason)
        return HTMLResponse(REJECTED_PAGE, status_code=e.error_code)
    logger.info("LTI launch: activity {} as {}", granted.access.activity_id, granted.access.role)
    return RedirectResponse(f"/#entrada={granted.token}", status_code=303, headers={"Cache-Control": "no-store"})


async def _launch_request(request: Request, config: Config) -> LaunchRequest:
    """Every field as sent, in order and blanks included, and the public URL (not the one a reverse proxy calls us
    by): the platform signed all of it."""
    try:
        body = (await request.body()).decode("utf-8")
        fields = parse_qsl(body, keep_blank_values=True, errors="strict", max_num_fields=MAX_FIELDS)
    except ValueError:
        raise LaunchRejectedException("the body is no form") from None
    return LaunchRequest(url=config.launch_url or "", fields=fields)
