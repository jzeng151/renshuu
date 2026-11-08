import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        conn = app.state.conn
        conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                     " VALUES ('学校','がっこう','school',5)")
        conn.execute("INSERT INTO kanji_items(kanji,jlpt_level,strokes,meanings,"
                     "on_readings,kun_readings,components,topo_order)"
                     " VALUES ('学',5,8,'[\"study\"]','[\"ガク\"]','[\"まなぶ\"]','[\"子\"]',1)")
        conn.commit()
        yield c


def test_vocab_detail_has_furigana_and_meaning(client):
    d = client.get("/api/items/vocab/1").json()
    assert d["meaning"] == "school"
    assert d["furigana"][0]["ruby"] == "がっこう"  # no kanji known yet


def test_kanji_detail_and_404s(client):
    d = client.get("/api/items/kanji/学").json()
    assert d["meanings"] == ["study"] and d["components"] == ["子"]
    assert client.get("/api/items/vocab/999").status_code == 404
    assert client.get("/api/items/wat/1").status_code == 422


def test_component_detail_has_meanings(client):
    client.app.state.conn.execute(
        "INSERT INTO components(component,strokes,meanings) VALUES ('子',3,'[\"child\"]')")
    d = client.get("/api/items/component/子").json()
    assert d["meanings"] == ["child"] and d["strokes"] == 3


def test_furigana_endpoint(client):
    r = client.post("/api/furigana", json={"text": "学校に行く"})
    assert r.status_code == 200
    assert any(t["ruby"] for t in r.json()["tokens"])


def test_vocab_detail_carries_romaji(client):
    assert client.get("/api/items/vocab/1").json()["romaji"] == "gakkou"


def test_kanji_detail_carries_reading_romaji(client):
    d = client.get("/api/items/kanji/学").json()
    assert d["on_romaji"] == ["gaku"] and d["kun_romaji"] == ["manabu"]


def test_furigana_endpoint_carries_sentence_romaji(client):
    r = client.post("/api/furigana", json={"text": "学校に行く", "romaji_mode": "all"})
    assert r.json()["romaji"] == "gakkou ni iku"


def test_furigana_endpoint_filters_unknown_and_off_modes(client):
    unknown = client.post("/api/furigana", json={"text": "学校に行く"}).json()
    assert unknown["romaji"] == "gakkou iku"
    off = client.post("/api/furigana", json={"text": "学校に行く",
                                              "furigana_mode": "off",
                                              "romaji_mode": "off"}).json()
    assert off["romaji"] == ""
    assert all(t["ruby"] is None for t in off["tokens"])


def test_furigana_and_romaji_modes_are_independent(client):
    romaji_only = client.post("/api/furigana", json={"text": "学校に行く",
                                                      "furigana_mode": "off",
                                                      "romaji_mode": "all"}).json()
    assert all(t["ruby"] is None for t in romaji_only["tokens"])
    assert romaji_only["romaji"] == "gakkou ni iku"
    furigana_only = client.post("/api/furigana", json={"text": "学校に行く",
                                                        "furigana_mode": "all",
                                                        "romaji_mode": "off"}).json()
    assert any(t["ruby"] for t in furigana_only["tokens"])
    assert furigana_only["romaji"] == ""
