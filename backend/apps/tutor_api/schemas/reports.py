"""Wire DTOs of the flags ("avisos") and of a session's model calls. Catalan names: the JSON the frontend reads."""

from typing import Self

from pydantic import BaseModel, Field

from apps.tutor_api.schemas.student_text import StudentText
from core.reports.application.report_filer import ReportFilerInput
from core.reports.domain.entities.report import MAX_COMMENT, MAX_SHOWN, Report, ReportMode, ReportStatus
from core.shared.llm_calls.domain.llm_call import LLMCall


class ReportRequest(BaseModel):
    mode: ReportMode
    sessio: StudentText | None = Field(default=None, max_length=64)
    on: StudentText = Field(default="", max_length=120)
    mostrat: StudentText = Field(default="", max_length=MAX_SHOWN)
    comentari: StudentText = Field(min_length=1, max_length=MAX_COMMENT, pattern=r"\S")
    pagina: StudentText = Field(default="", max_length=300)

    def to_domain(self) -> ReportFilerInput:
        return ReportFilerInput(
            mode=self.mode,
            session_id=self.sessio or None,
            where=self.on,
            shown=self.mostrat,
            comment=self.comentari,
            page=self.pagina,
        )


class ReportFiledResponse(BaseModel):
    id: str


class ReportResponse(BaseModel):
    id: str
    creat: float
    rol: str
    alumne: str | None  # the code this tool gave the reporter
    mode: str
    sessio: str | None
    on: str
    mostrat: str
    comentari: str
    pagina: str
    estat: str
    nota: str
    resolt: float | None

    @classmethod
    def from_entity(cls, r: Report) -> Self:
        return cls(
            id=r.id,
            creat=r.created_at,
            rol=r.role,
            alumne=r.reporter.participant_id if r.reporter else None,
            mode=r.mode,
            sessio=r.session_id,
            on=r.where,
            mostrat=r.shown,
            comentari=r.comment,
            pagina=r.page,
            estat=r.status,
            nota=r.note,
            resolt=r.resolved_at,
        )


class ReportStatusRequest(BaseModel):
    estat: ReportStatus
    nota: StudentText = Field(default="", max_length=MAX_COMMENT)


class ModelCallResponse(BaseModel):
    creat: float
    torn: int | None
    etapa: str
    model: str
    ok: bool
    latencia_ms: int | None
    tokens_entrada: int | None
    tokens_sortida: int | None
    error: str | None
    resposta: dict[str, object] | None
    sistema: str | None
    prompt: str | None

    @classmethod
    def from_entity(cls, c: LLMCall) -> Self:
        return cls(
            creat=c.created_at,
            torn=c.turn,
            etapa=c.stage,
            model=c.model,
            ok=c.ok,
            latencia_ms=c.latency_ms,
            tokens_entrada=c.input_tokens,
            tokens_sortida=c.output_tokens,
            error=c.error,
            resposta=c.response,
            sistema=c.system,
            prompt=c.prompt,
        )
