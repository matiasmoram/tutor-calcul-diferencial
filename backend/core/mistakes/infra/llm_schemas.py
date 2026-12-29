"""JSON schemas of the model stages. Keys and enum values are Catalan: the contract with the model."""

from core.mistakes.domain.values.llm_outputs import EXPLANATION_GRADES, NO_MISTAKE, SEVERITIES, WAYS_TO_SEE
from core.mistakes.domain.values.mistake_kind import PROBLEM_MISTAKE_KINDS, THEORY_MISTAKE_KINDS
from core.shared.llm.client import JsonObject

# Asked for more than one task, the author adds «compara-ho amb…» and points at the wrong claim; asked for a check, it gives
# the counterexample (docs/troba-l-error.md, Measurements).
_HINT: JsonObject = {
    "type": "string",
    "description": "Una sola tasca breu sobre el pas, en una frase, que l'alumne pugui fer sense saber on és l'error: "
    "escriure sencera una definició o l'enunciat d'un teorema, fer la llista del que s'afirma i buscar on es "
    "demostra, dibuixar-ho, refer un càlcul, anotar al costat de cada línia per a quins valors val, "
    "provar-ho amb un exemple senzill triat per ell. Ha de portar al lloc de l'error, però és l'alumne qui "
    "ha de veure què no quadra: no hi afegeixis una segona frase que digui amb què ho ha de comparar o en "
    "què s'ha de fixar, no anomenis l'aspecte que falla (el domini, el signe, el factor, el quantificador, "
    "la condició que falta), no donis cap contraexemple ni les seves dades, i no diguis quina afirmació "
    "falla ni quin és el teorema o el càlcul correcte.",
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


def hint_schema() -> JsonObject:
    """In the order they are written: what the hint is about and what it cannot say, before the hint."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["lectura", "delaten", "pista"],
        "properties": {
            "lectura": {"type": "string"},
            "delaten": {"type": "array", "items": {"type": "string"}},
            "pista": {"type": "string"},
        },
    }
