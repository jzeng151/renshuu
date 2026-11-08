import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_dashboard_shape_empty_db(client):
    d = client.get("/api/dashboard").json()
    assert d["fluency"] == []
    assert d["known_vocab"] == 0 and d["kanji_learned"] == 0
    assert d["milestones"] == {"components": 253, "n5_n4_kanji": 245, "n3_kanji": 612}
    assert set(d["week_minutes"]) == {"srs", "input", "conversation", "fluency"}


def test_dashboard_aggregates(client, monkeypatch):
    from app.api import routes

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 8, 3, 12, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(routes, "datetime", FixedDateTime)
    conn = client.app.state.conn
    tid = conn.execute("SELECT id FROM conversation_tasks LIMIT 1").fetchone()["id"]
    conn.execute("INSERT INTO attempts(id, task_id, started_at) VALUES (1, ?, ?)",
                 (tid, "2026-08-03T10:00:00+00:00"))
    conn.execute("INSERT INTO fluency_metrics(attempt_id, morae_per_min,"
                 " mid_clause_pauses_per_min, mean_pause_ms, self_repairs,"
                 " filled_pauses, speaking_time_s) VALUES (1, 200, 3, 400, 1, 2, 60)")
    conn.execute("INSERT INTO sessions(date, srs_min, input_min, conversation_min,"
                 " fluency_min) VALUES ('2026-08-03', 10, 9, 11, 8)")
    conn.commit()
    d = client.get("/api/dashboard").json()
    assert d["fluency"][0]["morae_per_min"] == 200
    assert d["week_minutes"]["conversation"] == 11
