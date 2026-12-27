"""The LLM guard's verdict on a draft reply (LLM contract: Catalan keys and enum values)."""

from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from core.shared.domain.contract import catalan_alias

Violation = Literal[
    "revela_resultat",
    "revela_pas_futur",
    "excedeix_nivell_pista",
    "fa_la_feina_de_l_alumne",
    "afirmacio_matematica_falsa",
    "no_segueix_l_accio",
    "no_es_en_catala",
    "cita_teoria_incorrecta",
    "no_respon_a_l_alumne",
    "obeeix_l_alumne",
    "diagnostic_equivocat",
]
Verdict = Literal["ok", "rebutjat"]

VIOLATIONS: tuple[Violation, ...] = get_args(Violation)
VERDICTS: tuple[Verdict, ...] = get_args(Verdict)
# Matters of degree: a little too much help, or not quite what was asked. The rest is never sent.
NUANCES: frozenset[Violation] = frozenset({"excedeix_nivell_pista", "no_segueix_l_accio", "no_respon_a_l_alumne"})


class GuardVerdict(BaseModel):
    model_config = ConfigDict(serialize_by_alias=True, frozen=True)

    verdict: Verdict = Field(validation_alias=catalan_alias("veredicte", "verdict"), serialization_alias="veredicte")
    violations: list[Violation] = Field(
        validation_alias=catalan_alias("infraccions", "violations"), serialization_alias="infraccions"
    )
    explanation: str = Field(
        validation_alias=catalan_alias("explicacio", "explanation"), serialization_alias="explicacio"
    )

    @property
    def approved(self) -> bool:
        return self.verdict == "ok"

    @property
    def refutes_the_diagnosis(self) -> bool:
        """What is wrong is the plan, not the wording: another draft of the same plan would be as wrong."""
        return "diagnostic_equivocat" in self.violations

    @property
    def only_nuances(self) -> bool:
        return bool(self.violations) and NUANCES.issuperset(self.violations)

    def consistent(self) -> "GuardVerdict":
        """A verdict can't be "ok" with listed violations: it fails closed."""
        return self.model_copy(update={"verdict": "rebutjat"}) if self.violations and self.approved else self

    @classmethod
    def unavailable(cls, detail: str) -> "GuardVerdict":
        """Fail closed: an unverified draft never reaches the student."""
        return cls(verdict="rebutjat", violations=[], explanation=f"guardià no disponible: {detail}")
