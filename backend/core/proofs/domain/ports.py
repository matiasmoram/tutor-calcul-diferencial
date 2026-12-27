from typing import Protocol

from core.proofs.domain.entities.proof import ProofCatalog


class ProofSource(Protocol):
    def load(self) -> ProofCatalog: ...
