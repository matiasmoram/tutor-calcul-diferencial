from pydantic import BaseModel

from core.access.domain.entities.access import Access
from core.access.domain.entities.activity import Activity
from core.access.domain.entities.participant import Participant
from core.access.domain.exceptions import LaunchRejectedException
from core.access.domain.ports import LaunchAuthenticator
from core.access.domain.repository import (
    AccessRepository,
    ActivityRepository,
    ExportKeyRepository,
    LaunchNonceRepository,
    ParticipantRepository,
)
from core.access.domain.services.launch_rules import LAUNCH_WINDOW_S, check_fresh, nonce_of, read_launch
from core.access.domain.values.access_token import AccessToken
from core.access.domain.values.launch import Launch
from core.access.domain.values.launch_request import LaunchRequest
from core.shared.domain.clock import Clock


class GrantedAccess(BaseModel):
    token: AccessToken  # the only time it exists outside the browser
    access: Access


class LaunchReceiver:
    """Lets in whoever a learning platform sends: an authentic, fresh, unrepeated launch becomes an access.

    The nonce is spent only after the signature is verified, so nobody can burn the nonces of real launches."""

    def __init__(
        self,
        authenticator: LaunchAuthenticator,
        participants: ParticipantRepository,
        activities: ActivityRepository,
        accesses: AccessRepository,
        nonces: LaunchNonceRepository,
        keys: ExportKeyRepository,
        clock: Clock,
    ) -> None:
        self._authenticator = authenticator
        self._participants = participants
        self._activities = activities
        self._accesses = accesses
        self._nonces = nonces
        self._keys = keys
        self._clock = clock

    async def receive(self, request: LaunchRequest) -> GrantedAccess:
        now = self._clock.now()
        if not self._authenticator.is_authentic(request):
            raise LaunchRejectedException("the signature is not the platform's")
        launch = read_launch(request)
        check_fresh(request, now)
        # Remembered for twice the window: a launch dated ahead of our clock stays fresh that long.
        if not await self._nonces.use(nonce_of(request), now, now - 2 * LAUNCH_WINDOW_S):
            raise LaunchRejectedException("the nonce was used already")
        return await self._let_in(launch, now)

    async def _let_in(self, launch: Launch, now: float) -> GrantedAccess:
        await self._accesses.forget_ended(now)
        participant = await self._participants.known_as(Participant.enrol(launch.platform, launch.user_id, now))
        activity = await self._activities.known_as(
            Activity.open(launch.platform, launch.resource_link_id, launch.context_id, launch.title, now)
        )
        token = AccessToken.generate()
        access = Access.grant(token, participant.id, activity.id, launch.role, now)
        await self._accesses.add(access)
        if not access.is_professor:
            # No longer teaching this activity: their program must not go on reading it.
            await self._keys.revoke(access.owner)
        return GrantedAccess(token=token, access=access)
