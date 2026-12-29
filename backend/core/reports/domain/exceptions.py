from core.shared.domain.exceptions import DomainException


class ReportsException(DomainException):
    pass


class ReportNotFoundException(ReportsException):
    """Unknown, or not one this professor may see: the same answer for both."""

    def __init__(self, report_id: str) -> None:
        super().__init__("Avís desconegut", 404)
        self.report_id = report_id
