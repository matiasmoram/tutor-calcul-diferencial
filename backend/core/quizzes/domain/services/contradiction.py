from core.course.domain.entities.course import Course
from core.quizzes.domain.entities.statement import Statement
from core.shared.domain.ids import TheoryItemId


def contradicted_result(statement: Statement, course: Course) -> TheoryItemId | None:
    """The result of the notes that a false statement twists: the only one its solution cites. With several, nothing says
    which one it is; nor with a definition beside it if what changed is a quantifier, that may be the definition's."""
    if statement.verdict != "fals":
        return None
    items = [course.theory[i] for i in statement.theory if i in course.theory]
    results = [it.id for it in items if it.is_result]
    if statement.trap == "quantificadors" and any(it.kind == "definicio" for it in items):
        return None
    return results[0] if len(results) == 1 else None
