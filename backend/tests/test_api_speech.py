import httpx
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    from app.speech.tts import TTSClient
    def tts_handler(request):
        if request.url.path == "/speakers":
            return httpx.Response(200, json=[
                {"name": "四国めたん", "styles": [{"name": "ノーマル", "id": 2}]},
            ])
        if request.url.path == "/audio_query":
            return httpx.Response(200, json={"speedScale": 1.0})
        return httpx.Response(200, content=b"RIFFfake")
    tts = TTSClient(base_url="http://test", cache_dir=tmp_path,
                    transport=httpx.MockTransport(tts_handler))
    app = create_app(tts=tts)
    with TestClient(app) as c:
        yield c


def test_tts_endpoint_returns_wav(client):
    r = client.get("/api/tts", params={"text": "こんにちは", "speed": 1.0})
    assert r.status_code == 200
    assert r.content == b"RIFFfake"
    assert r.headers["content-type"] == "audio/wav"


def test_tts_rejects_long_text(client):
    r = client.get("/api/tts", params={"text": "あ" * 600})
    assert r.status_code == 422


def test_tts_speakers_are_named(client):
    assert client.get("/api/tts/speakers").json() == [
        {"id": 2, "name": "四国めたん", "style": "ノーマル"},
    ]


def test_asr_rejects_empty_upload(client):
    r = client.post("/api/asr", files={"audio": ("a.webm", b"", "audio/webm")})
    assert r.status_code == 422


def test_attempt_metrics_endpoint(client):
    words = [{"w": "昨日", "start": 0.0, "end": 0.4},
             {"w": "見ました。", "start": 0.5, "end": 1.1}]
    conn_app = client.app
    conn = conn_app.state.conn
    conn.execute("INSERT INTO attempts(task_id, started_at) VALUES (1, 't')")
    conn.commit()
    r = client.post("/api/attempts/1/metrics", json={"segments": [words]})
    assert r.status_code == 200
    assert r.json()["speaking_time_s"] == 1.1
    row = conn.execute("SELECT * FROM fluency_metrics WHERE attempt_id=1").fetchone()
    assert row is not None
