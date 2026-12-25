import pytest

from core.shared.domain.quotes import quote_present

WRITTEN = r"Als altres costats: sobre $y=x^2$ queda $8x^3-x^2+1$, que creix."


@pytest.mark.parametrize("wrap", ['"{}"', "«{}»", "“{}”", "{}"])
def test_quotation_marks_around_the_students_words_are_not_part_of_them(wrap: str) -> None:
    assert quote_present(wrap.format(r"sobre $y=x^2$ queda $8x^3-x^2+1$"), WRITTEN)


def test_words_the_student_did_not_write_are_still_refused() -> None:
    assert not quote_present('"sobre $y=x^3$ queda $8x^3$"', WRITTEN)
    assert not quote_present('""', WRITTEN)
