"""JSON schemas of the model stages. Keys and enum values are Catalan: the contract with the model."""

from core.mistakes.domain.values.llm_outputs import EXPLANATION_GRADES, NO_MISTAKE, SEVERITIES, WAYS_TO_SEE
from core.mistakes.domain.values.mistake_kind import PROBLEM_MISTAKE_KINDS, THEORY_MISTAKE_KINDS
from core.shared.llm.client import JsonObject

# A hint that turns the wrong claim into a question («garanteix…?») tells the student which claim is wrong, and one that
# gives the counterexample leaves nothing but arithmetic (docs/troba-l-error.md, Measurements).
_HINT: JsonObject = {
    "type": "string",
    "description": "Una tasca breu que porti l'alumne al lloc on ha de mirar: rellegir una definició i comparar-la amb el "
    "que s'ha escrit, fer la llista dels casos, refer un càlcul del pas, buscar on es fa servir cada hipòtesi. No hi "
    "posis cap contraexemple ni les dades (funció, conjunt, punt, valors) amb què falla l'afirmació: trobar-les és feina "
    "de l'alumne. No diguis quina afirmació falla, no la converteixis en pregunta («garanteix…?», «és realment…?», "
    "«n'hi ha prou amb…?», «per a tot…?») i no avancis què en sortirà.",
}


def generation_schema(theory: bool = False) -> JsonObject:
    props: JsonObject = {
        "fragments": {"type": "array", "items": {"type": "string"}},
        "errors": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["fragment", "cita", "tipus", "explicacio", "correccio", "pista"],
                "properties": {
                    "fragment": {"type": "integer", "description": "Número del fragment (1 = el primer)."},
                    "cita": {"type": "string"},
                    "tipus": {
                        "type": "string",
                        "enum": list(THEORY_MISTAKE_KINDS if theory else PROBLEM_MISTAKE_KINDS),
                    },
                    "explicacio": {"type": "string"},
                    "correccio": {"type": "string"},
                    "pista": _HINT,
                },
            },
        },
    }
    required = ["fragments", "errors"]
    if theory:
        props["n_enunciat"] = {
            "type": "integer",
            "description": "Quants dels primers fragments són l'enunciat (1 a 3).",
        }
        required = ["n_enunciat", "fragments", "errors"]
    return {"type": "object", "additionalProperties": False, "required": required, "properties": props}


def verification_schema() -> JsonObject:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["problemes", "valoracio"],
        "properties": {
            "problemes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["fragment", "cita", "gravetat", "explicacio"],
                    "properties": {
                        "fragment": {"type": "integer"},
                        "cita": {"type": "string"},
                        "gravetat": {"type": "string", "enum": list(SEVERITIES)},
                        "explicacio": {"type": "string"},
                    },
                },
            },
            "valoracio": {"type": "string"},
        },
    }


_FRAGMENTS: JsonObject = {"type": "array", "items": {"type": "string"}}


def resolution_schema(step_ids: list[str] | None) -> JsonObject:
    """Stage A. Problems: one part per sheet step (`step_ids`); theory (None): the statement, then titled stages."""
    if step_ids is None:
        part: JsonObject = {
            "type": "object",
            "additionalProperties": False,
            "required": ["titol", "fragments"],
            "properties": {"titol": {"type": "string"}, "fragments": _FRAGMENTS},
        }
        return {
            "type": "object",
            "additionalProperties": False,
            "required": ["enunciat", "parts"],
            "properties": {"enunciat": _FRAGMENTS, "parts": {"type": "array", "items": part}},
        }
    part = {
        "type": "object",
        "additionalProperties": False,
        "required": ["pas", "fragments"],
        "properties": {"pas": {"type": "string", "enum": step_ids}, "fragments": _FRAGMENTS},
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["parts"],
        "properties": {"parts": {"type": "array", "items": part}},
    }


def _findings(n_fragments: int, defended: bool = False) -> JsonObject:
    """`defended`: each problem is argued against, and how it shows is said, before its severity is decided."""
    first: JsonObject = {"defensa": {"type": "string"}, "com_es_veu": {"type": "string", "enum": list(WAYS_TO_SEE)}}
    return {
        "type": "array",
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fragment", "cita", *(first if defended else ()), "gravetat", "explicacio"],
            "properties": {
                "fragment": {"type": "integer", "enum": list(range(1, n_fragments + 1))},
                "cita": {"type": "string"},
                **(first if defended else {}),
                "gravetat": {"type": "string", "enum": list(SEVERITIES)},
                "explicacio": {"type": "string"},
            },
        },
    }


def resolution_verification_schema(n_fragments: int) -> JsonObject:
    """The blind check of the correct resolution (stage A): the findings, and whether it reaches the result."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["problemes", "valoracio", "arriba_al_resultat"],
        "properties": {
            "problemes": _findings(n_fragments),
            "valoracio": {"type": "string"},
            "arriba_al_resultat": {"type": "boolean"},
        },
    }


def corruption_schema(n_fragments: int, theory: bool = False) -> JsonObject:
    """Stage B: the edits of one part (fragments numbered inside the part) and the error they make."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["apte", "canvis", "cita", "tipus", "explicacio", "correccio", "pista"],
        "properties": {
            "apte": {"type": "boolean"},
            "canvis": {
                "type": "array",
                "description": "D'1 a 3 canvis; el primer és l'error.",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["fragment", "original", "nou"],
                    "properties": {
                        "fragment": {"type": "integer", "enum": list(range(1, n_fragments + 1))},
                        "original": {"type": "string"},
                        "nou": {"type": "string"},
                    },
                },
            },
            "cita": {"type": "string"},
            "tipus": {"type": "string", "enum": list(THEORY_MISTAKE_KINDS if theory else PROBLEM_MISTAKE_KINDS)},
            "explicacio": {"type": "string"},
            "correccio": {"type": "string"},
            "pista": _HINT,
        },
    }


def part_verification_schema(n_fragments: int) -> JsonObject:
    """The blind check of one corrupted part (stage C), fragments numbered inside the part."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["problemes", "valoracio", "context_correcte", "alerta_context"],
        "properties": {
            "problemes": _findings(n_fragments, defended=True),
            "valoracio": {"type": "string"},
            "context_correcte": {"type": "boolean"},
            "alerta_context": {"type": "string"},
        },
    }


# The page numbers the text as paragraphs; «fragment» is a word of the prompts.
_FOR_STUDENT: JsonObject = {
    "type": "string",
    "description": "Anomena els fragments «paràgraf 1», mai «fragment», i no hi escriguis cap codi (a1, e2).",
}


def judgement_schema() -> JsonObject:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["motiu", "versemblanca", "evident"],
        "properties": {
            "motiu": {"type": "string"},
            "versemblanca": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
            "evident": {"type": "boolean"},
        },
    }


def grading_schema(annotation_ids: list[str], mistake_ids: list[str]) -> JsonObject:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["avaluacions", "resum"],
        "properties": {
            "avaluacions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["anotacio", "error", "explicacio", "feedback"],
                    "properties": {
                        "anotacio": {"type": "string", "enum": annotation_ids},
                        "error": {"type": "string", "enum": [*mistake_ids, NO_MISTAKE]},
                        "explicacio": {"type": "string", "enum": list(EXPLANATION_GRADES)},
                        "feedback": _FOR_STUDENT,
                    },
                },
            },
            "resum": _FOR_STUDENT,
        },
    }
