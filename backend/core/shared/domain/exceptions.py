class DomainException(Exception):
    """Base of every context's exceptions. ``error_code`` is the HTTP status the API layer translates this to.
    ``field`` names the part of the request the message is about, when it is one."""

    def __init__(self, message: str, error_code: int, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.field = field
