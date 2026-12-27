"""The authored proofs of "Ordena la demostració", loaded once per test run (read-only)."""

from functools import cache

from core.proofs.domain.entities.proof import Proof, ProofCatalog
from core.proofs.domain.values.ids import ProofId
from core.proofs.infra.yaml_proof_source import YamlProofSource
from settings import BACKEND_DIR


@cache
def authored_proofs() -> ProofCatalog:
    return YamlProofSource(BACKEND_DIR / "demostracions").load()


def authored_proof(proof_id: str) -> Proof:
    return authored_proofs().proof(ProofId(proof_id))
