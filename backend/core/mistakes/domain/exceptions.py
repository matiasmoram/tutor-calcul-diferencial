from core.mistakes.domain.values.difficulty import Difficulty
from core.mistakes.domain.values.layout import Layout
from core.shared.domain.exceptions import DomainException


class MistakesException(DomainException):
    pass


class MistakeSourceRequiredException(MistakesException):
    def __init__(self) -> None:
        super().__init__("Cal indicar un exercici o un resultat dels apunts (només un).", 422)


class UnknownTheoryResultException(MistakesException):
    """Not an item of the notes, or one without a proof (not eligible for the theory activity)."""

    def __init__(self, item_id: str) -> None:
        super().__init__("Resultat dels apunts desconegut o sense demostració", 404)
        self.item_id = item_id


class MistakeExerciseNotFoundException(MistakesException):
    def __init__(self, exercise_id: str) -> None:
        super().__init__("Document desconegut", 404)
        self.exercise_id = exercise_id


class MistakeExerciseNotReadyException(MistakesException):
    """Nothing ready for the source and difficulty, and this caller may not start a generation."""

    def __init__(self, source_id: str, difficulty: Difficulty) -> None:
        super().__init__(
            "Encara no hi ha cap document preparat per a aquest tema i dificultat. "
            "Prova una altra dificultat o demana-ho al professorat.",
            409,
        )
        self.source_id = source_id
        self.difficulty = difficulty


class MistakeSessionNotFoundException(MistakesException):
    def __init__(self, session_id: str) -> None:
        super().__init__("Sessió desconeguda", 404)
        self.session_id = session_id


class InvalidAnnotationsException(MistakesException):
    def __init__(self, message: str) -> None:
        super().__init__(message, 422)


class GradingInProgressException(MistakesException):
    """The session is claimed: by a grading, or by a hint being written."""

    def __init__(self) -> None:
        super().__init__("Encara s'està responent a la petició anterior. Espera uns segons i torna-ho a provar.", 409)


class MistakeGradingTimeoutException(MistakesException):
    """The grading did not finish within its deadline; nothing was stored, the student can resubmit."""

    def __init__(self, session_id: str) -> None:
        super().__init__("La correcció ha trigat massa. Torna-ho a provar.", 504)
        self.session_id = session_id


class MistakeSessionAlreadyGradedException(MistakesException):
    """Another grading of the session was stored first (a claim that went stale was taken over)."""

    def __init__(self, session_id: str) -> None:
        super().__init__("Aquest document ja s'ha corregit.", 409)
        self.session_id = session_id


class MistakeGenerationTimeoutException(MistakesException):
    """The generation did not finish within its deadline (the attempts paid are in the call log)."""

    def __init__(self, deadline_s: float) -> None:
        super().__init__("La generació ha trigat massa. Torna-ho a provar.", 504)


class MistakeLayoutMismatchException(MistakesException):
    """A session graded through the other layout's use case: per parts on the whole-document grading, or the
    other way round."""

    def __init__(self, session_id: str, layout: Layout) -> None:
        if layout == "per_parts":
            message = "Aquest document es corregeix part per part."
        else:
            message = "Aquest document es corregeix sencer, no per parts."
        super().__init__(message, 409)
        self.session_id = session_id
        self.layout = layout


class UnknownMistakePartException(MistakesException):
    """Not a part of the document, or a part without an error (nothing to grade or hint)."""

    def __init__(self, part: int) -> None:
        super().__init__("Part desconeguda", 404)
        self.part = part


class MistakePartOutOfOrderException(MistakesException):
    def __init__(self, part: int) -> None:
        super().__init__("Primer cal corregir la part anterior.", 409)
        self.part = part


class MistakePartAlreadyGradedException(MistakesException):
    """Another grading of the part was stored first (a claim that went stale was taken over)."""

    def __init__(self, session_id: str, part: int) -> None:
        super().__init__("Aquesta part ja s'ha corregit.", 409)
        self.session_id = session_id
        self.part = part


class NoHintsLeftException(MistakesException):
    def __init__(self) -> None:
        super().__init__("Ja has demanat totes les pistes d'aquesta part.", 409)


class HintUnavailableException(MistakesException):
    """No new hint could be written and the student already has the stored one. Nothing is recorded: they can ask again."""

    def __init__(self) -> None:
        super().__init__("Ara mateix no surt cap pista nova. Torna-ho a provar d'aquí a una estona.", 503)


class MistakePartsUnavailableException(MistakesException):
    """A source that cannot be split into at least 2 parts, so it has no step-by-step document."""

    def __init__(self, source_id: str) -> None:
        super().__init__("Aquest exercici no es pot fer pas a pas: només té una part. Tria'n un altre.", 422)
        self.source_id = source_id


class MistakeGenerationFailedException(MistakesException):
    """Every attempt was rejected by validation or verification: the models answered, but nothing good enough."""

    def __init__(self, attempts: int, reasons: list[str] | None = None) -> None:
        super().__init__(
            "Aquesta vegada no n'ha sortit cap de prou bo i l'hem descartat. Torna-ho a provar: cada intent és diferent.",
            503,
        )
        self.attempts = attempts
        # Why each attempt was rejected: for professors and logs (`str(e)`), never in `message`, which the API shows.
        self.reasons = reasons or []
        if self.reasons:
            self.args = ("\n".join([self.message, *(f"  - {r}" for r in self.reasons)]),)


class OfflineDocumentRejectedException(MistakesException):
    """A document written or reviewed outside the app does not pass the gates of the pipeline it stands for."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems), 422)
        self.problems = problems


class AuthoredDocumentException(MistakesException):
    """A sheet cannot make a document by itself (offline authoring only)."""

    def __init__(self, exercise_id: str, reasons: list[str]) -> None:
        super().__init__(f"{exercise_id}: {'; '.join(reasons)}", 422)
        self.reasons = reasons
