"""The authored proofs (`demostracions/tema<N>.yaml`). Catalan keys, read through the entities' aliases."""

from pathlib import Path

import yaml
from pydantic import ValidationError

from core.proofs.domain.entities.proof import Proof, ProofCatalog
from core.proofs.domain.exceptions import InvalidProofContentException
from core.proofs.domain.ports import ProofSource
from core.proofs.domain.values.ids import ProofId


class YamlProofSource(ProofSource):
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def load(self) -> ProofCatalog:
        proofs: dict[ProofId, Proof] = {}
        for path in sorted(self._directory.glob("tema*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for raw in data.get("demostracions", []):
                try:
                    proof = Proof.model_validate(raw)
                except ValidationError as e:
                    raise InvalidProofContentException(
                        f"{path.name}: demostració «{raw.get('id')}» invàlida: {e}"
                    ) from e
                if proof.id in proofs:
                    raise InvalidProofContentException(f"{path.name}: demostració «{proof.id}» repetida")
                proofs[proof.id] = proof
        return ProofCatalog(proofs=proofs)
