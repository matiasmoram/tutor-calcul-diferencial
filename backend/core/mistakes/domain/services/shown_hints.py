from core.mistakes.domain.entities.mistake_session import MistakeSession
from core.mistakes.domain.entities.parted_mistake_exercise import PartedMistakeExercise
from core.mistakes.domain.values.asked_hint import AskedHint


def shown_hints(
    session: MistakeSession, document: PartedMistakeExercise, asked: list[AskedHint]
) -> dict[int, list[AskedHint]]:
    """The hints the student has of each hinted part, oldest first. A part hinted before the hints were kept had the
    stored one."""
    return {
        part: [h for h in asked if h.part == part] or _stored(session, document, part) for part in session.hinted_parts
    }


def _stored(session: MistakeSession, document: PartedMistakeExercise, part: int) -> list[AskedHint]:
    mistake = document.part(part).mistake
    if mistake is None:
        return []
    return [AskedHint(part=part, marks=[], message="", text=mistake.hint, live=False, at=session.created_at)]
