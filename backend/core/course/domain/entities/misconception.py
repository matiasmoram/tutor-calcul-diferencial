from pydantic import BaseModel


class Misconception(BaseModel):
    """One entry of the course's shared catalogue of misconceptions (`backend/concepcions.yaml`): what a common
    mistake of any sheet is an instance of, so a professor can count them across exercises."""

    id: str
    name: str
    description: str
