from fastapi import APIRouter, Depends

from apps.tutor_api.dependencies import (
    entered_activity,
    get_config,
    is_professor,
    may_generate,
    must_enter,
    runs_the_tool,
)
from apps.tutor_api.schemas.access import AccessResponse
from apps.tutor_api.schemas.config import ConfigResponse, StageResponse
from core.access.application.access_resolver import EnteredActivity
from core.shared.llm.infra.stage_configs import stage_configs
from settings import Config, api_key_variable

router = APIRouter()


@router.get("/api/config")
async def get_app_config(
    config: Config = Depends(get_config),
    professor: bool = Depends(is_professor),
    admin: bool = Depends(runs_the_tool),
    generation_allowed: bool = Depends(may_generate),
    entered: EnteredActivity | None = Depends(entered_activity),
    must: bool = Depends(must_enter),
) -> ConfigResponse:
    access = AccessResponse.from_entity(entered) if entered else None
    if not (admin or config.DEMO_MODE):
        return ConfigResponse(panell_professor=professor, pot_generar=generation_allowed, acces=access, cal_entrar=must)
    return ConfigResponse(
        panell_professor=professor,
        pot_generar=generation_allowed,
        acces=access,
        cal_entrar=must,
        provider=config.LLM_PROVIDER,
        api_key=bool(config.api_key(api_key_variable(config))),
        stages={
            stage: StageResponse(model=c.model, effort=c.effort, max_tokens=c.max_tokens)
            for stage, c in stage_configs(config).items()
        },
    )
