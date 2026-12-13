import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        # seed a little vocab through the app's own connection
        conn = app.state.conn
        for i in range(3):
            conn.execute(
                "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,5)",
                (f"w{i}", "あいう"[i], f"m{i}"))
        conn.commit()
        yield c


def test_review_answer_then_due_roundtrip(client):
    r = client.post("/api/reviews/answer", json={
        "item_type": "vocab", "item_id": "1", "direction": "recognition", "rating": 3})
    assert r.status_code == 200
    assert r.json()["state"] in ("Learning", "Review")
    r = client.get("/api/reviews/due?limit=10")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_review_answer_duplicate_request_is_applied_once(client):
    body = {"item_type": "vocab", "item_id": "1", "direction": "recognition",
            "rating": 3, "request_id": "answer-1"}
    first = client.post("/api/reviews/answer", json=body)
    duplicate = client.post("/api/reviews/answer", json=body)
    assert duplicate.json() == first.json()
    assert client.app.state.conn.execute(
        "SELECT COUNT(*) FROM review_requests").fetchone()[0] == 1


def test_placement_flow(client):
    r = client.post("/api/placement/start", json={"per_level": 2})
    state = r.json(); sid = state["session_id"]
    assert set(state["item"]) == {"reading", "index", "choices"}
    while not state["done"]:
        r = client.post(f"/api/placement/{sid}/answer",
                        json={"index": state["item"]["index"], "known": False})
        assert r.status_code == 200
        state = r.json()
    assert state["result"]["status"] == "finished"


def test_kanji_lessons_endpoint(client):
    r = client.get("/api/lessons/kanji/next?n=3")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_error_mapping_and_limit_clamp(client):
    assert client.get("/api/reviews/due?limit=0").status_code == 422
    r = client.post("/api/placement/9999/answer", json={"index": 0, "known": True})
    assert r.status_code == 404
    assert client.post("/api/placement/9999/finish").status_code == 404
    r = client.post("/api/placement/start", json={"per_level": 2})
    sid = r.json()["session_id"]
    r = client.post(f"/api/placement/{sid}/answer", json={"index": 999, "known": True})
    assert r.status_code == 422


def test_request_body_validation(client):
    bad = {"item_type": "vocab", "item_id": "1", "direction": "recognition", "rating": 7}
    assert client.post("/api/reviews/answer", json=bad).status_code == 422
    bad = {"item_type": "bogus", "item_id": "1", "direction": "recognition", "rating": 3}
    assert client.post("/api/reviews/answer", json=bad).status_code == 422
    assert client.post("/api/placement/start", json={"per_level": -1}).status_code == 422
    assert client.post("/api/placement/start", json={"per_level": 61}).status_code == 422
