from core.shared.domain.exceptions import DomainException


class ProofException(DomainException):
    pass


class UnknownProofException(ProofException):
    def __init__(self, proof_id: str) -> None:
        super().__init__("Demostració desconeguda", 404)
        self.proof_id = proof_id


class UnknownQuestionException(ProofException):
    def __init__(self, proof_id: str, number: int) -> None:
        super().__init__("Pregunta desconeguda", 404)
        self.proof_id = proof_id
        self.number = number


class InvalidOrderException(ProofException):
    """A line the proof does not have, or the same one twice: the page is older than the content."""

    def __init__(self) -> None:
        super().__init__("Aquesta demostració ha canviat. Torna a carregar la pàgina.", 422)


class InvalidProofContentException(ProofException):
    """The authored proofs are inconsistent (a malformed entry, a repeated id, an item the notes do not have)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, 500)
