from core.shared.domain.exceptions import DomainException


class AccessException(DomainException):
    pass


class LaunchRejectedException(AccessException):
    """``reason`` is for the server log: whoever forges a launch learns nothing from the answer."""

    def __init__(self, reason: str) -> None:
        super().__init__("No s'ha pogut verificar l'accés des de la plataforma del curs.", 401)
        self.reason = reason


class AccessEndedException(AccessException):
    """The token is unknown, malformed or expired."""

    def __init__(self) -> None:
        super().__init__("La sessió ha caducat. Torna a obrir l'activitat des d'Atenea.", 401)


class AccessRequiredException(AccessException):
    """The tool is open only to those who enter from the learning platform."""

    def __init__(self) -> None:
        super().__init__("Per fer servir el tutor, obre l'activitat des d'Atenea.", 401)


class ProfessorsOnlyException(AccessException):
    def __init__(self) -> None:
        super().__init__("Només per al professorat.", 403)


class ExportKeyEndedException(AccessException):
    """The key is unknown, malformed, expired or replaced by another one."""

    def __init__(self) -> None:
        super().__init__("La clau no és vàlida o ha caducat. Genera'n una de nova al panell del professorat.", 401)


class AllowanceInUseException(AccessException):
    """What is left of the day's allowance is in progress: it may be free again as soon as that ends."""

    def __init__(self) -> None:
        super().__init__("Ja hi ha en curs tot el que queda per avui. Espera que acabi i torna-ho a provar.", 429)


class AllowanceSpentException(AccessException):
    """What one student may use in a day is spent, until the day changes in `retry_after_s` seconds."""

    def __init__(self, message: str, retry_after_s: int) -> None:
        super().__init__(message, 429)
        self.retry_after_s = retry_after_s


class GenerationsSpentException(AllowanceSpentException):
    def __init__(self, limit: int, entered: bool, retry_after_s: int) -> None:
        exercises, made = ("1 exercici", "s'ha") if limit == 1 else (f"{limit} exercicis", "s'han")
        super().__init__(
            f"Avui ja has generat {exercises}. Demà en podràs generar més; mentrestant pots fer els que ja hi ha."
            if entered
            else f"Avui ja {made} generat {exercises} sense entrar des d'Atenea. Entra-hi per generar-ne tu, "
            "o fes els que ja hi ha.",
            retry_after_s,
        )


class AnswersSpentException(AllowanceSpentException):
    def __init__(self, limit: int, entered: bool, retry_after_s: int) -> None:
        super().__init__(
            f"Avui ja has fet servir totes les respostes i correccions del tutor ({limit}). Demà podràs continuar."
            if entered
            else f"Avui ja s'han fet servir totes les respostes i correccions del tutor ({limit}) per a qui no entra "
            "des d'Atenea. Entra-hi per continuar.",
            retry_after_s,
        )
