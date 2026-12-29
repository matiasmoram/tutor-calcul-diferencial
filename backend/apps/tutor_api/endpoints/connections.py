from fastapi import APIRouter, Depends

from apps.tutor_api.connections import get_connection_finder
from apps.tutor_api.dependencies import get_course
from apps.tutor_api.schemas.connections import PracticeResponse
from core.connections.application.connection_finder import ConnectionFinder
from core.course.domain.entities.course import Course

router = APIRouter()


@router.get("/api/connexions/{item_id}")
async def practice_of_a_result(
    item_id: str,
    course: Course = Depends(get_course),
    finder: ConnectionFinder = Depends(get_connection_finder),
) -> PracticeResponse:
    """What there is about a result of the notes. Only of results: what there is about an exercise comes with the reply
    that closes it."""
    return PracticeResponse.from_entity((await finder.now()).about(course.theory_item(item_id).id))
