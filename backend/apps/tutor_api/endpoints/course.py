from fastapi import APIRouter, Depends

from apps.tutor_api.dependencies import get_course, get_course_map, get_notions
from apps.tutor_api.schemas.course import (
    PROBLEMS_PDF,
    CourseMapResponse,
    NeighbourhoodResponse,
    ResultNameResponse,
    SheetResponse,
    SheetSummaryResponse,
    TheoryIndexResponse,
    TheoryItemResponse,
    TopicIndexResponse,
    pdf_url,
)
from core.course.domain.entities.course import Course
from core.course.domain.entities.notion import Notion
from core.course.domain.services.course_map import CourseMap

router = APIRouter()


@router.get("/api/llistes")
async def list_sheets(course: Course = Depends(get_course)) -> list[SheetSummaryResponse]:
    return [SheetSummaryResponse.from_entity(s) for s in course.sheets.values()]


@router.get("/api/llistes/{sheet_id}")
async def get_sheet(sheet_id: str, course: Course = Depends(get_course)) -> SheetResponse:
    sheet = course.sheet(sheet_id)
    return SheetResponse.from_entity(sheet, [course.exercise(e) for e in sheet.exercise_ids])


@router.get("/api/teoria")
async def theory_index(
    course: Course = Depends(get_course), notions: list[Notion] = Depends(get_notions)
) -> TheoryIndexResponse:
    """Every item of the notes, grouped by topic, with a link to its page in the PDF, and how results are named."""
    topics = [
        TopicIndexResponse.from_entity(t, [it for it in course.theory.values() if it.topic == t.number])
        for t in course.topics
    ]
    names = [ResultNameResponse.from_entity(n) for n in notions if n.names_a_result]
    return TheoryIndexResponse(temes=topics, noms=names, problemes_pdf=pdf_url(PROBLEMS_PDF))


@router.get("/api/teoria/{item_id}")
async def get_theory_item(item_id: str, course: Course = Depends(get_course)) -> TheoryItemResponse:
    return TheoryItemResponse.from_entity(course.theory_item(item_id))


@router.get("/api/mapa")
async def whole_map(course_map: CourseMap = Depends(get_course_map)) -> CourseMapResponse:
    """What rests on what in the notes. Exercises are not in it: what they need is asked for one by one."""
    return CourseMapResponse.from_entity(course_map)


@router.get("/api/mapa/{node}")
async def map_around(node: str, course_map: CourseMap = Depends(get_course_map)) -> NeighbourhoodResponse:
    """What a result of the notes needs and what needs it, or what to know before an exercise."""
    return NeighbourhoodResponse.from_entity(course_map.around(node))
