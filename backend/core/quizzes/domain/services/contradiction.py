from core.course.domain.entities.course import Course
from core.quizzes.domain.entities.statement import Statement
from core.shared.domain.ids import TheoryItemId


def contradicted_result(statement: Statement, course: Course) -> TheoryItemId | None:
    """The result of the notes that a false statement twists: the only one its solution cites, definitions and examples
    apart. With none or several nothing says which one it is."""
    if statement.verdict != "fals":
        return None
    results = [i for i in statement.theory if i in course.theory and course.theory[i].is_result]
    return results[0] if len(results) == 1 else None
