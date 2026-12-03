from pydantic import BaseModel, ConfigDict


class LaunchRequest(BaseModel):
    """What the learning platform posted to open the tool: the form fields as they arrived, and the URL they were sent
    to (both are signed). Nothing in it is trusted until the signature is verified."""

    model_config = ConfigDict(frozen=True)

    url: str
    fields: list[tuple[str, str]]

    def field(self, name: str) -> str:
        """The field's value without surrounding spaces; "" if it was not sent."""
        return next((v.strip() for k, v in self.fields if k == name), "")
