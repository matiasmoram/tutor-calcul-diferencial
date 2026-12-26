"""The statistics page of the professors: counts and averages of a scope, never who did what."""

from datetime import date
from typing import Self

from pydantic import BaseModel

from core.course.domain.entities.course import Course
from core.mistakes.domain.services.statistics import MistakeStatistics
from core.quizzes.application.statistics_reader import QuizReport
from core.shared.domain.attendance import Attendance
from core.tutoring.domain.services.statistics import ExerciseStatistics, TutorStatistics


class WeekResponse(BaseModel):
    inici: date
    sessions: int


class UseResponse(BaseModel):
    alumnes: int
    sessions: int
    anonimes: int
    setmanes: list[WeekResponse]

    @classmethod
    def from_entity(cls, attendance: Attendance) -> Self:
        return cls(
            alumnes=attendance.students,
            sessions=attendance.sessions,
            anonimes=attendance.anonymous_sessions,
            setmanes=[WeekResponse(inici=w.start, sessions=w.sessions) for w in attendance.weeks],
        )


class SourceNameResponse(BaseModel):
    id: str
    etiqueta: str
    llista: str | None  # of an exercise the collection has, to link to it

    @classmethod
    def of(cls, source_id: str, course: Course) -> Self:
        if exercise := course.exercises.get(source_id):
            label = f"Tema {exercise.topic}, {exercise.label}" if exercise.topic else exercise.label
            return cls(id=source_id, etiqueta=label or source_id, llista=exercise.sheet_id)
        if item := course.theory.get(source_id):
            return cls(id=source_id, etiqueta=item.label, llista=None)
        topic = next((t for t in course.topics if source_id == f"tema-{t.number}"), None)
        return cls(id=source_id, etiqueta=f"Tema {topic.number}" if topic else source_id, llista=None)


class HardStepResponse(BaseModel):
    titol: str
    sessions: int


class TutorExerciseResponse(BaseModel):
    exercici: SourceNameResponse
    sessions: int
    alumnes: int
    resoltes: int
    amb_pas_mostrat: int
    missatges: float
    pas_dificil: HardStepResponse | None

    @classmethod
    def from_entity(cls, found: ExerciseStatistics, course: Course) -> Self:
        hard = found.hard_step
        exercise = course.exercises.get(found.exercise_id)
        titles = {s.id: s.title for s in exercise.steps} if exercise else {}
        return cls(
            exercici=SourceNameResponse.of(found.exercise_id, course),
            sessions=found.sessions,
            alumnes=found.students,
            resoltes=found.solved,
            amb_pas_mostrat=found.helped,
            missatges=round(found.messages, 1),
            pas_dificil=HardStepResponse(titol=titles.get(hard.step_id, hard.step_id), sessions=hard.sessions)
            if hard
            else None,
        )


class MisconceptionResponse(BaseModel):
    nom: str
    descripcio: str
    sessions: int
    exercicis: int


class TutorStatisticsResponse(BaseModel):
    sessions: int
    resoltes: int
    amb_pas_mostrat: int
    exercicis: list[TutorExerciseResponse]
    concepcions: list[MisconceptionResponse]

    @classmethod
    def from_entity(cls, found: TutorStatistics, course: Course) -> Self:
        return cls(
            sessions=len(found.visits),
            resoltes=found.solved,
            amb_pas_mostrat=found.helped,
            exercicis=[TutorExerciseResponse.from_entity(e, course) for e in found.exercises],
            concepcions=[
                MisconceptionResponse(
                    nom=course.misconceptions[m.misconception_id].name,
                    descripcio=course.misconceptions[m.misconception_id].description,
                    sessions=m.sessions,
                    exercicis=m.exercises,
                )
                for m in found.misconceptions
            ],
        )


class MistakeSourceResponse(BaseModel):
    font: SourceNameResponse
    sessions: int
    alumnes: int
    nota: int
    trobats: int
    total: int


class MistakeKindResponse(BaseModel):
    tipus: str
    trobats: int
    total: int


class MistakeStatisticsResponse(BaseModel):
    obertes: int
    lliurades: int
    nota: int | None
    trobats: int
    total: int
    falsos_positius: int
    fonts: list[MistakeSourceResponse]
    tipus: list[MistakeKindResponse]

    @classmethod
    def from_entity(cls, found: MistakeStatistics, course: Course) -> Self:
        return cls(
            obertes=found.opened,
            lliurades=len(found.visits),
            nota=None if found.score is None else round(found.score),
            trobats=found.found,
            total=found.total,
            falsos_positius=found.false_positives,
            fonts=[
                MistakeSourceResponse(
                    font=SourceNameResponse.of(s.source_id, course),
                    sessions=s.sessions,
                    alumnes=s.students,
                    nota=round(s.score),
                    trobats=s.found,
                    total=s.total,
                )
                for s in found.sources
            ],
            tipus=[MistakeKindResponse(tipus=k.kind, trobats=k.found, total=k.total) for k in found.kinds],
        )


class QuizSourceResponse(BaseModel):
    font: SourceNameResponse
    sessions: int
    alumnes: int
    nota: int
    encerts: int
    justificades: int
    total: int


class MissedStatementResponse(BaseModel):
    font: SourceNameResponse
    enunciat: str
    veredicte: str
    fallades: int
    respostes: int


class QuizStatisticsResponse(BaseModel):
    obertes: int
    lliurades: int
    nota: int | None
    encerts: int
    justificades: int  # right, with a right justification
    total: int
    fonts: list[QuizSourceResponse]
    afirmacions: list[MissedStatementResponse]

    @classmethod
    def from_entity(cls, report: QuizReport, course: Course) -> Self:
        found = report.statistics
        return cls(
            obertes=found.opened,
            lliurades=len(found.visits),
            nota=None if found.grade is None else round(found.grade),
            encerts=found.correct,
            justificades=found.justified,
            total=found.total,
            fonts=[
                QuizSourceResponse(
                    font=SourceNameResponse.of(s.source_id, course),
                    sessions=s.sessions,
                    alumnes=s.students,
                    nota=round(s.grade),
                    encerts=s.correct,
                    justificades=s.justified,
                    total=s.total,
                )
                for s in found.sources
            ],
            afirmacions=[
                MissedStatementResponse(
                    font=SourceNameResponse.of(m.source_id, course),
                    enunciat=m.statement.statement,
                    veredicte=m.statement.verdict,
                    fallades=m.count.missed,
                    respostes=m.count.answers,
                )
                for m in report.missed
            ],
        )


class StatisticsResponse(BaseModel):
    us: UseResponse
    tutor: TutorStatisticsResponse
    errades: MistakeStatisticsResponse
    afirmacions: QuizStatisticsResponse
