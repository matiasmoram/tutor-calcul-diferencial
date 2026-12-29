from core.shared.domain.exceptions import DomainException


class ConnectionsException(DomainException):
    pass


class InvalidBrokenResultsException(ConnectionsException):
    def __init__(self, wrong: str) -> None:
        super().__init__(f"connexions/trencats.yaml: {wrong}", 500)
