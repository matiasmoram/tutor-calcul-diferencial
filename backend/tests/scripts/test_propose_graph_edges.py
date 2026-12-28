import yaml

from tests.scripts.loader import load_script

script = load_script("propose_graph_edges")
FILE = """# A comment
descartades:
- {item: A, resultat: X}
propostes:
- {item: A, resultat: Y}
- {item: B, resultat: Z}
"""


def test_only_the_items_asked_for_change_and_what_was_rejected_stays_out() -> None:
    found = [{"item": "A", "resultat": "X"}, {"item": "A", "resultat": "W"}]
    text = script.merged(FILE, {"A"}, found, ["A", "B"])
    data = yaml.safe_load(text)
    assert text.startswith("# A comment\n")
    assert [(p["item"], p["resultat"]) for p in data["propostes"]] == [("A", "W"), ("B", "Z")]
    assert data["descartades"] == [{"item": "A", "resultat": "X"}]
