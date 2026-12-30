from enum import StrEnum, auto


class HintSituation(StrEnum):
    """Where the marks of a student who asks for a hint stand against the part's error, as code reads it."""

    NOTHING_MARKED = auto()
    ON_THE_MISTAKE_UNEXPLAINED = auto()
    ON_THE_MISTAKE_EXPLAINED = auto()  # rightly or not: that takes reading the reason
    ON_A_CONSEQUENCE = auto()  # a later paragraph that is wrong only because of the error
    ELSEWHERE = auto()  # one mark, on something correct
    SEVERAL_PLACES = auto()  # a part has one error, so the student has yet to choose
