import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_plan_shape_and_deliberate_cap(client):
    plan = client.get("/api/session/plan?minutes=40").json()
    assert plan["block_minutes"] == 10
    assert plan["conversation"]["task"]["register"] in ("casual", "polite", "keigo")
    assert plan["fluency"]["timers"] == [120, 90, 60]
    assert "lessons" in plan["srs"] and "due_count" in plan["srs"]
    assert isinstance(plan["retell_task_id"], int)
    # 20-minute session halves each block; deliberate study never exceeds 1/4
    assert client.get("/api/session/plan?minutes=20").json()["block_minutes"] == 5


def test_session_log_inserted(client):
    body = {"srs_min": 9.5, "input_min": 10, "conversation_min": 11, "fluency_min": 8}
    assert client.post("/api/session/log", json=body).status_code == 200
    row = client.app.state.conn.execute("SELECT * FROM sessions").fetchone()
    assert row["conversation_min"] == 11 and row["date"]


def test_retell_attempt_created_on_hidden_task(client):
    r = client.post("/api/session/retell")
    assert r.status_code == 200
    aid = r.json()["attempt_id"]
    conn = client.app.state.conn
    task_id = conn.execute("SELECT task_id FROM attempts WHERE id=?", (aid,)).fetchone()[0]
    hidden = conn.execute("SELECT hidden FROM conversation_tasks WHERE id=?",
                          (task_id,)).fetchone()[0]
    assert hidden == 1
    # metrics endpoint accepts it like any attempt
    m = client.post(f"/api/attempts/{aid}/metrics", json={"segments": []})
    assert m.status_code == 200
