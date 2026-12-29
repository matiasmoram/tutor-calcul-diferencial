from pydantic import BaseModel

from apps.tutor_api.schemas.access import AccessResponse


class StageResponse(BaseModel):
    model: str


class ConfigResponse(BaseModel):
    panell_professor: bool
    # Whether this viewer may start a live generation (TUTOR_GENERACIO); otherwise only the ready ones open.
    pot_generar: bool
    # The activity the viewer entered from (an LTI launch); null for a viewer who did not.
    acces: AccessResponse | None = None
    # Whether this viewer has to enter from the platform before practising (TUTOR_ACCES).
    cal_entrar: bool = False
    # Whoever runs the tool (the professor key, or demo mode): reads every flag and the model calls behind it.
    operador: bool = False
    # The model setup, for whoever runs the tool and demo mode only: null for anyone else.
    provider: str | None = None
    api_key: bool | None = None
    stages: dict[str, StageResponse] | None = None
