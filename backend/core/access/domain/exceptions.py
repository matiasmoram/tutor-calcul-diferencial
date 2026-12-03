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
