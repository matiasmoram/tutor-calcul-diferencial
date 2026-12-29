import hashlib


def text_hash(*texts: str) -> str:
    """Of what somebody (or the checker) has read: if it changes, it has to be read again."""
    return hashlib.sha256("\n".join(texts).encode()).hexdigest()[:12]
