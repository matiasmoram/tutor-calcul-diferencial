from core.mistakes.domain.entities.mistake_exercise import DeclaredMistake
from core.mistakes.domain.values.hint_situation import HintSituation
from core.mistakes.domain.values.located_annotation import LocatedAnnotation


def read_situation(marks: list[LocatedAnnotation], mistake: DeclaredMistake) -> HintSituation:
    if not marks:
        return HintSituation.NOTHING_MARKED
    if all(m.overlapping for m in marks):
        explained = any(m.comment for m in marks)
        return HintSituation.ON_THE_MISTAKE_EXPLAINED if explained else HintSituation.ON_THE_MISTAKE_UNEXPLAINED
    if len(marks) > 1:
        return HintSituation.SEVERAL_PLACES
    [mark] = marks
    return HintSituation.ON_A_CONSEQUENCE if carries_consequence(mark, mistake) else HintSituation.ELSEWHERE


def carries_consequence(mark: LocatedAnnotation, mistake: DeclaredMistake) -> bool:
    """Marked in another paragraph that the error also changed."""
    return mark.fragment != mistake.fragment and mistake.id in mark.candidates
