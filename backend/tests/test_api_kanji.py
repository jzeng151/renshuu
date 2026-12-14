import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    svg_dir = tmp_path / "kanjivg" / "kanji"
    svg_dir.mkdir(parents=True)
    (svg_dir / f"{ord('学'):05x}.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><path d="M1 1"/></svg>')
    monkeypatch.setenv("KANJIVG_DIR", str(svg_dir))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        conn = app.state.conn
        conn.execute("INSERT INTO kanji_items(kanji,jlpt_level,strokes,meanings,"
                     "on_readings,kun_readings,components,topo_order)"
                     " VALUES ('学',5,8,'[\"study\"]','[\"ガク\"]','[\"まなぶ\"]','[\"子\"]',1)")
        conn.execute("INSERT INTO components(component,strokes) VALUES ('子',3)")
        conn.commit()
        yield c


def test_svg_served_and_missing_404(client):
    r = client.get("/api/kanji/学/svg")
    assert r.status_code == 200
    assert "image/svg+xml" in r.headers["content-type"]
    assert client.get("/api/kanji/鬱/svg").status_code == 404
    assert client.get("/api/kanji/ab/svg").status_code == 422


def test_lessons_complete_marks_and_seeds(client):
    lessons = [{"kind": "component", "target": "子"},
               {"kind": "kanji", "target": "学"}]
    r = client.post("/api/lessons/complete", json={"lessons": lessons})
    assert r.status_code == 200
    conn = client.app.state.conn
    assert conn.execute("SELECT taught FROM components WHERE component='子'").fetchone()[0] == 1
    dirs = {r["direction"] for r in conn.execute(
        "SELECT direction FROM knowledge_state WHERE item_type='kanji' AND item_id='学'")}
    assert dirs == {"recognition", "production"}
    answer = {"item_type": "kanji", "item_id": "学", "direction": "recognition", "rating": 4}
    scheduled = client.post("/api/reviews/answer", json=answer).json()
    r = client.post("/api/lessons/complete", json={"lessons": lessons})
    assert r.status_code == 200
    reviews = conn.execute("SELECT direction, due FROM knowledge_state WHERE item_type='kanji' AND item_id='学'")
    assert dict(reviews)['recognition'] == scheduled['due']
    assert [card['direction'] for card in client.get('/api/reviews/due').json()] == ['production']


def test_pace_preview_endpoint(client):
    assert client.get("/api/lessons/kanji/pace_preview?pace=10").json()[
        "projected_kanji_reviews_per_day"] == 120
    assert client.get("/api/lessons/kanji/pace_preview?pace=99").status_code == 422
