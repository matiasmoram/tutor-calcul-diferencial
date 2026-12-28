from fastapi.testclient import TestClient


def test_sheets_and_a_sheet_with_its_exercises(api: TestClient) -> None:
    sheets = api.get("/api/llistes").json()
    assert {s["id"] for s in sheets} >= {"tema-2"} and all(s["n_exercicis"] == len(s["exercicis"]) for s in sheets)
    sheet = api.get("/api/llistes/tema-2").json()
    assert sheet["exercicis"][0]["llista"] == "tema-2" and sheet["problemes"][0]["exercicis"]
    assert api.get("/api/llistes/nope").status_code == 404


def test_theory_index_and_items(api: TestClient) -> None:
    index = api.get("/api/teoria").json()
    assert len(index["temes"]) == 6 and index["problemes_pdf"].startswith("/pdf/")
    item = index["temes"][2]["items"][0]
    full = api.get(f"/api/teoria/{item['id']}").json()
    assert full["etiqueta"] == item["etiqueta"] and full["pdf"].startswith("/pdf/")
    assert api.get("/api/teoria/T9.999").status_code == 404


def test_the_theory_index_says_how_results_are_called_by_name(api: TestClient) -> None:
    names = api.get("/api/teoria").json()["noms"]
    assert next(n for n in names if n["id"] == "T2.23")["text"] == ["(teorema de )?Weiers?trass"]
    # A longer name of something the notes do not state is there too, so that it is not taken for the shorter one.
    assert any(n["id"] is None and "valor mitjà" in n["text"][0] for n in names)
    # «Teorema de Taylor» is one result until T5.13 and another one from T5.14 on: only the one that lasts.
    assert [(n["id"], n["des_de"]) for n in names if n["text"] == ["(teorema|fórmula) de Taylor"]] == [
        ("T5.14", "T5.14")
    ]
    assert not [n for n in names if n["id"] == "T1.24"]  # a notion, not a result


def test_the_map_around_a_result(api: TestClient) -> None:
    around = api.get("/api/mapa/T2.23").json()
    needs = {n["id"]: n for n in around["necessita"]}
    assert "la demostració fa servir «compacte»" in needs["T1.24"]["motius"] and needs["T1.24"]["proposta"] is False
    assert needs["T2.21"]["proposta"] is True and needs["T2.21"]["motius"][0].startswith("proposta sense revisar")
    assert needs["T1.12"]["motius"] == []  # behind another one
    assert "T2.33" in {n["id"] for n in around["serveix"]}
    assert "t2-15a" in {n["id"] for n in api.get("/api/mapa/T1.24").json()["exercicis"]}
    assert api.get("/api/mapa/T9.999").status_code == 404 and api.get("/api/mapa/t9-99").status_code == 404


def test_the_whole_map_is_only_of_the_notes(api: TestClient) -> None:
    whole = api.get("/api/mapa").json()
    assert "T1.28" in whole["cita"]["T1.26"] and "T1.24" in whole["usa"]["T2.23"]
    assert "T2.21" in whole["proposada"]["T2.23"]
    assert not [i for items in whole.values() for i in items if i.startswith("t")]


def test_config_and_static_frontend(api: TestClient) -> None:
    cfg = api.get("/api/config").json()
    assert cfg["panell_professor"] is True and cfg["provider"] == "openai" and cfg["api_key"] is True
    assert "diagnosis" in cfg["stages"]
    assert api.get("/").status_code == 200 and "html" in api.get("/").headers["content-type"]
