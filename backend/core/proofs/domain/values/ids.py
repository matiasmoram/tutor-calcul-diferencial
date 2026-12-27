import re

from core.proofs.domain.exceptions import UnknownProofException
from core.shared.domain.checked_value import CheckedStr


class ProofId(CheckedStr):
    """A proof, ``<words>`` in kebab case, e.g. ``extrem-condicionat``. Not the id of the item of the notes: one item
    may have several proofs."""

    PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


class LineKey(CheckedStr):
    """What the student's page calls a line: it says nothing about the line."""

    PATTERN = re.compile(r"[0-9a-f]{12}")


def proof_id_of(text: str) -> ProofId:
    """The id from a request: a malformed one is a proof that does not exist."""
    try:
        return ProofId(text)
    except ValueError:
        raise UnknownProofException(text) from None
