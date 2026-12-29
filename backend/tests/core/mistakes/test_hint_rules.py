"""What code decides of a live hint: the situation of the student who asks, and what cannot be shown to them."""

import pytest

from core.mistakes.domain.entities.annotation import Annotation
from core.mistakes.domain.services.grading import locate_annotations
from core.mistakes.domain.services.hint_guard import draft_problems, hint_problems
from core.mistakes.domain.services.hint_situation import read_situation
from core.mistakes.domain.values.asked_hint import AskedHint
from core.mistakes.domain.values.hint_brief import HintBrief, HintDraft
from core.mistakes.domain.values.hint_situation import HintSituation
from core.mistakes.domain.values.located_annotation import LocatedAnnotation
from tests.core.mistakes.builders import corruption, edit, parted

# Paragraph 3 says the bound, reversed; paragraph 4 carries it on: «Per tant $|f(x,y)|\ge |x|$».
DOCUMENT = parted(
    errors={
        2: corruption(
            [edit(1, "x^4 \\le", "x^4 \\ge"), edit(2, "\\le |x|", "\\ge |x|")],
            "Com que $x^4 \\ge x^4+y^2$",
        )
    }
)
VIEW = DOCUMENT.view(2)
MISTAKE = VIEW.mistakes[0].model_copy(
    update={
        "explanation": "Com que $y^2\\ge 0$, sumar-lo no fa més petit el terme. Per exemple, a $(0,1)$ diria $0\\ge 1$.",
        "correction": "Cal escriure $x^4 \\le x^4+y^2$, i la fita surt igual que abans.",
    }
)


def mark(on: str, comment: str = "", key: str = "a1") -> Annotation:
    """A mark on these words of the part under review."""
    [fragment] = [i for i in VIEW.annotatable if on in VIEW.fragments[i - 1]]
    start = VIEW.fragments[fragment - 1].index(on)
    return Annotation(id=key, fragment=fragment, start=start, end=start + len(on), comment=comment)


ON_IT = mark("$x^4 \\ge x^4+y^2$")
ELSEWHERE = mark("el quocient està fitat", "no ho està")
CONSEQUENCE = mark("$|f(x,y)|\\ge |x|$", key="a2")


def brief(*marks: Annotation, message: str = "", earlier: list[AskedHint] | None = None) -> HintBrief:
    located: list[LocatedAnnotation] = locate_annotations(VIEW, list(marks))
    return HintBrief(
        view=VIEW,
        mistake=MISTAKE,
        situation=read_situation(located, MISTAKE),
        marks=located,
        message=message,
        earlier=earlier or [],
    )


def given(text: str) -> AskedHint:
    return AskedHint(part=2, marks=[], message="", text=text, live=True, at=1.0)


@pytest.mark.parametrize(
    ("marks", "situation"),
    [
        ([], HintSituation.NOTHING_MARKED),
        ([ON_IT], HintSituation.ON_THE_MISTAKE_UNEXPLAINED),
        ([ON_IT.model_copy(update={"comment": "està girada"})], HintSituation.ON_THE_MISTAKE_EXPLAINED),
        ([ELSEWHERE], HintSituation.ELSEWHERE),
        ([CONSEQUENCE], HintSituation.ON_A_CONSEQUENCE),
        ([ON_IT, CONSEQUENCE], HintSituation.SEVERAL_PLACES),
    ],
)
def test_the_situation_is_read_from_the_marks_without_a_model(
    marks: list[Annotation], situation: HintSituation
) -> None:
    assert brief(*marks).situation == situation


@pytest.mark.parametrize(
    "hint",
    [
        "Dona a $x$ i a $y$ uns valors senzills i calcula els dos costats de cada comparació. Es compleixen totes?",
        "Fes la llista de les comparacions d'aquesta part i mira quin terme de més té cada costat.",
        "Escriu d'on surt cada afirmació dels paràgrafs 3 i 4.",
        "Escriu d'on surt cada afirmació dels paràgrafs 3-4.",
        "Escriu en dos paràgrafs què diu cada comparació.",
        "Escriu què afirma el paràgraf 3 i què afirma el 4.",
        "Copia el que diu cada fragment, segons la definició que faci servir.",
    ],
)
def test_a_hint_that_only_sends_the_student_to_work_can_be_shown(hint: str) -> None:
    assert hint_problems(hint, brief()) == []


@pytest.mark.parametrize(
    ("hint", "problem"),
    [
        ("", "buida"),
        ("Una. Dues. Tres. Quatre.", "massa llarga"),
        ("Mira $x^4 i torna-hi.", "entre $...$"),
        ("Mira $\\noexisteix{x}$.", "LaTeX que no existeixen"),
        ("Rellegeix [T2.12].", "codi intern"),
        ("L'error és en una comparació.", "on és l'error"),
        ("Has encertat el lloc: ara digues per què.", "on és l'error"),
        ("Hauria de dir «$a\\le b$».", "on és l'error"),
        ("Recorda que $y^2 \\geq 0$ i torna-hi.", "dona fórmules"),
        ("Prova-ho al punt $(0,1)$.", "dona fórmules"),
        ("Pensa que sumar-lo no fa més petit cap terme.", "copia l'explicació"),
        ("Compara $x^4$ amb $x^4+y^2$.", "només surt allà"),
        ("Torna a mirar el paràgraf 3.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf $3$.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf número 3.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf tres.", "paràgraf que no ha marcat"),
        ("Torna a mirar el 3r paràgraf.", "paràgraf que no ha marcat"),
        ("Torna a mirar el tercer paràgraf.", "paràgraf que no ha marcat"),
        ("Torna a mirar el primer paràgraf de la part.", "paràgraf que no ha marcat"),
        ("Torna a mirar l'últim paràgraf.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf nº 3.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf (3).", "paràgraf que no ha marcat"),
        ("Torna a mirar el 3r. paràgraf.", "paràgraf que no ha marcat"),
        ("Torna a mirar el paràgraf primer.", "paràgraf que no ha marcat"),
        ("Torna a mirar el fragment 3.", "paràgraf que no ha marcat"),
        ("Repassa els paràgrafs 3 i 4, sobretot el 3.", "paràgraf que no ha marcat"),
        ("Compara x^4 amb x^4 + y^2.", "només surt allà"),
        ("Recorda que y^2 ≥ 0 i torna-hi.", "dona fórmules"),
        ('Què hi ha darrere de cada "com que"?', "cita la frase de l'error"),
        ("Què hi ha darrere de cada “com que”?", "cita la frase de l'error"),
        ('Hauria de dir "el contrari".', "on és l'error"),
        ("Què hi ha darrere de cada «com que»?", "cita la frase de l'error"),
    ],
)
def test_a_hint_that_gives_the_answer_or_cannot_be_read_is_refused(hint: str, problem: str) -> None:
    problems = hint_problems(hint, brief())
    assert any(problem in p for p in problems), problems


def test_what_the_student_has_marked_or_written_is_no_secret() -> None:
    about_the_mark = "Al paràgraf 3 compares $x^4$ amb $x^4+y^2$: quin dels dos és més gran, i per què?"
    assert hint_problems(about_the_mark, brief()) and hint_problems(about_the_mark, brief(ELSEWHERE))
    assert hint_problems(about_the_mark, brief(ON_IT)) == []
    about_the_message = "Dius que $y^2\\ge 0$: què en surt, si el sumes a un terme?"
    assert hint_problems(about_the_message, brief(message="jo sé que $y^2\\ge 0$, però…")) == []


def test_a_statement_that_is_all_wrong_has_no_place_to_hide() -> None:
    whole = brief()
    text = VIEW.fragments[MISTAKE.fragment - 1]
    whole.mistake = MISTAKE.model_copy(update={"quote": text, "start": 0, "end": len(text)})
    assert hint_problems("Què vol dir que el quocient estigui fitat per $|x|$?", whole) == []


def test_a_hint_the_student_already_has_is_refused() -> None:
    first = "Fes la llista de les comparacions d'aquesta part i mira què té de més cada costat."
    again = "Fes la llista de les comparacions d'aquesta part i mira què hi té de més cada costat."
    other = "Dona valors senzills a les variables i calcula els dos costats de la primera que hagis apuntat."
    assert hint_problems(again, brief(earlier=[given(first)])) == ["repeteix una pista que l'alumne ja té"]
    assert hint_problems(other, brief(earlier=[given(first)])) == []


def test_a_student_is_stuck_when_a_hint_changed_nothing_in_their_marks() -> None:
    explained = ON_IT.model_copy(update={"comment": "està girada"})
    after = given("Prova-ho.").model_copy(update={"marks": [ON_IT]})
    assert not brief(ON_IT).is_stuck
    assert brief(ON_IT, message="no ho veig", earlier=[after]).is_stuck
    assert not brief(explained, earlier=[after]).is_stuck
    insisting = ELSEWHERE.model_copy(update={"comment": "que sí, que no ho està"})
    on_the_step = after.model_copy(update={"marks": [ELSEWHERE]})
    assert brief(insisting, earlier=[on_the_step]).is_stuck
    assert brief(explained, earlier=[after, after]).is_stuck  # the last one


@pytest.mark.parametrize(
    ("giveaway", "hint", "refused"),
    [
        ("compacte", "Quins dels conjunts del pas són compactes?", True),
        ("contínua", "Mira on es fa servir la continuïtat.", True),
        ("ordre dels quantificadors", "Compara l'ordre dels quantificadors.", True),
        ("$x=0$", "Què passa quan $x = 0$?", True),
        ("derivada de $\\arcsin$", "Calcula la derivada de $\\arcsin t$.", True),
        ("signe", "Mira els signes.", True),
        ("compacte", "Escriu d'on surt cada afirmació del pas.", False),
        ("fitat", "Dius que no està fitat: per què?", False),  # the student has marked it
        ("sandvitx", "Parles del sandvitx: escriu-ne l'enunciat.", False),  # and has written it
        ("", "Escriu d'on surt cada afirmació del pas.", False),
    ],
)
def test_a_hint_does_not_name_what_its_writer_said_would_give_the_error_away(
    giveaway: str, hint: str, refused: bool
) -> None:
    draft = HintDraft(text=hint, giveaways=[giveaway, "allò altre"])
    problems = draft_problems(draft, brief(ELSEWHERE, message="i el sandvitx?"))
    assert [p for p in problems if "delata" in p] == (
        [f"anomena el que delata l'error: «{giveaway}»"] if refused else []
    )


THREE = [ON_IT, ELSEWHERE.model_copy(update={"id": "a3"}), CONSEQUENCE]


@pytest.mark.parametrize(
    ("hint", "problem"),
    [
        ("La bona és la del paràgraf 3.", "l'alumne l'ha encertat"),
        ("Digues en què es basa la marca del paràgraf 3.", "una de les marques"),
        ("Digues en què es basa la primera marca.", "una de les marques"),
        ("Digues en què es basa la marca 1.", "una de les marques"),
        ("Queda't amb la primera marca.", "l'alumne l'ha encertat"),
        ("Pots conservar la marca número 1.", "l'alumne l'ha encertat"),
        ("Esborra la marca del paràgraf 4.", "l'alumne l'ha encertat"),
        ("Descarta la segona marca i explica l'altra.", "l'alumne l'ha encertat"),
        ("Compara $x^4$ amb $x^4+y^2$.", "només surt allà"),
        ("Què hi ha darrere de «com que»?", "cita la frase de l'error"),
    ],
)
def test_with_several_marks_the_one_on_the_error_is_still_a_secret(hint: str, problem: str) -> None:
    problems = hint_problems(hint, brief(*THREE))
    assert any(problem in p for p in problems), problems


@pytest.mark.parametrize(
    "hint",
    [
        "Digues en què es basa la marca del paràgraf 3 i la del paràgraf 4.",
        "Digues en què es basa la primera marca, després la segona marca i al final la tercera marca.",
        "Posa a prova la segona marca amb dos valors teus.",
        "Queda't amb la marca que no puguis justificar.",
    ],
)
def test_with_several_marks_a_hint_can_speak_of_all_of_them_or_of_a_wrong_one(hint: str) -> None:
    assert hint_problems(hint, brief(*THREE)) == []


def test_the_text_of_the_document_pasted_in_the_message_is_not_the_students() -> None:
    pasted = " ".join(VIEW.fragments[i - 1] for i in VIEW.annotatable)
    about_it = "Compara $x^4$ amb $x^4+y^2$."
    assert hint_problems(about_it, brief(message=pasted)) and hint_problems(
        about_it, brief(message=f"No ho veig: {pasted}")
    )
    assert hint_problems(about_it, brief(message="jo compararia $x^4$ amb $x^4+y^2$")) == []
    named = HintDraft(text="Mira on surt el quocient.", giveaways=["quocient"])
    assert draft_problems(named, brief(message=pasted)) and not draft_problems(named, brief(message="el quocient, no?"))


@pytest.mark.parametrize("giveaways", [[], ["", " "]])
def test_a_writer_who_does_not_say_what_to_keep_is_asked_again(giveaways: list[str]) -> None:
    [problem] = draft_problems(HintDraft(text="Escriu d'on surt cada afirmació.", giveaways=giveaways), brief())
    assert "delaten" in problem
