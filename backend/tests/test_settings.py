import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    with TestClient(create_app()) as c:
        yield c


def test_setting_default_then_override(client):
    assert client.get("/api/settings/kanji_pace").json()["value"] == 7
    assert client.put("/api/settings/kanji_pace", json={"value": 10}).status_code == 200
    assert client.get("/api/settings/kanji_pace").json()["value"] == 10
    assert client.get("/api/settings/furigana_mode").json()["value"] == "unknown"
    assert client.get("/api/settings/romaji_mode").json()["value"] == "unknown"
    assert client.get("/api/settings/tts_speed").json()["value"] == 1.0
    assert client.get("/api/settings/tts_speaker").json()["value"] == 1
    assert client.get("/api/settings/timezone").json()["value"] == "America/New_York"
    assert client.put("/api/settings/furigana_mode", json={"value": "all"}).status_code == 200
    assert client.get("/api/settings/furigana_mode").json()["value"] == "all"
    assert client.put("/api/settings/tts_speed", json={"value": 1.25}).status_code == 200
    assert client.put("/api/settings/tts_speaker", json={"value": 3}).status_code == 200


def test_kanji_pace_validated_and_unknown_key_404(client):
    assert client.put("/api/settings/kanji_pace", json={"value": 99}).status_code == 422
    assert client.put("/api/settings/furigana_mode", json={"value": "sometimes"}).status_code == 422
    assert client.put("/api/settings/romaji_mode", json={"value": "sometimes"}).status_code == 422
    assert client.put("/api/settings/tts_speed", json={"value": 2}).status_code == 422
    assert client.put("/api/settings/tts_speed", json={"value": True}).status_code == 422
    assert client.put("/api/settings/tts_speaker", json={"value": -1}).status_code == 422
    assert client.put("/api/settings/tts_speaker", json={"value": 1.5}).status_code == 422
    assert client.put("/api/settings/timezone", json={"value": "not/a-zone"}).status_code == 422
    assert client.get("/api/settings/nope").status_code == 404
    assert client.put("/api/settings/nope", json={"value": 1}).status_code == 404


def test_retell_task_seeded_but_hidden(client):
    from app.engine.scenarios import SCENARIOS
    tasks = client.get("/api/conversation/tasks").json()
    retell_id = client.get("/api/session/plan").json()["retell_task_id"]
    assert retell_id not in {t["id"] for t in tasks}
    assert sorted(t["title"] for t in tasks) == sorted(s["title"] for s in SCENARIOS)
