from typing import Protocol


class ReadyPool(Protocol):
    """What can be opened now without generating anything."""

    async def documents(self) -> frozenset[str]:
        """The exercises and results with a document of "Troba l'error"."""
        ...

    async def quizzes(self) -> frozenset[str]:
        """The topics and results with a quiz of "Cert o fals"."""
        ...
