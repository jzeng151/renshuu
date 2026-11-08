import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_seed_has_coarse_n5_n4_groups(client):
    points = client.get("/api/grammar").json()
    levels = {p["jlpt_level"] for p in points}
    assert {4, 5} <= levels
    assert len(points) >= 20


def test_authoring_roundtrip_and_duplicate_409(client):
    body = {"pattern": "〜わけではない", "jlpt_level": 3,
            "explanation": "partial negation: it is not that ...",
            "examples": ["高いわけではない。"]}
    r = client.post("/api/grammar", json=body)
    assert r.status_code == 200
    assert client.post("/api/grammar", json=body).status_code == 409
    detail = client.get(f"/api/items/grammar/{r.json()['id']}").json()
    assert detail["pattern"] == "〜わけではない"


def test_checklist_seeds_knowledge_state(client):
    points = client.get("/api/grammar").json()
    ids = [p["id"] for p in points[:3]]
    assert client.post("/api/grammar/checklist", json={"known_ids": ids}).status_code == 200
    conn = client.app.state.conn
    n = conn.execute("SELECT COUNT(*) FROM knowledge_state WHERE item_type='grammar'"
                     " AND state='Review'").fetchone()[0]
    assert n == 3
    # replay-safe: re-posting must not error or duplicate
    assert client.post("/api/grammar/checklist", json={"known_ids": ids}).status_code == 200
    assert conn.execute("SELECT COUNT(*) FROM knowledge_state WHERE item_type='grammar'").fetchone()[0] == 3
