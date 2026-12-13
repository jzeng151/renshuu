import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.speech.llm import LLMClient


@pytest.fixture
def open_client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "outcomes.db"))

    def start():
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, json={"message": {"content": "はい。"}}))
        app = create_app(llm=LLMClient(base_url="http://test", transport=transport))
        return TestClient(app)

    return start


def attempt(client, task, text="お願いします。", *, finish=True):
    start = client.post("/api/conversation/start", json={"task_id": task["id"]}).json()
    cid = start["conversation_id"]
    if text is not None:
        turn = client.post(f"/api/conversation/{cid}/turn", json={"text": text})
        assert turn.status_code == 200
    if not finish:
        return cid
    return client.post(f"/api/conversation/{cid}/finish").json()["attempt_id"]


def rate(client, attempt_id, outcome):
    return client.put(f"/api/attempts/{attempt_id}/outcome", json={"outcome": outcome})


def test_finish_can_be_retried_after_restart_without_reopening_the_attempt(open_client):
    timestamp = 'SELECT finished_at FROM attempts WHERE id=?'
    with open_client() as client:
        task = client.get('/api/conversation/tasks').json()[0]
        cid = attempt(client, task)
        retell = client.post('/api/session/retell').json()['attempt_id']
        finished = client.app.state.conn.execute(timestamp, (cid,)).fetchone()[0]
    with open_client() as restarted:
        assert restarted.post(f'/api/conversation/{cid}/finish').json() == {'attempt_id': cid}
        assert restarted.post(f'/api/conversation/{cid}/turn', json={'text': 'はい'}).status_code == 404
        assert restarted.app.state.conn.execute(timestamp, (cid,)).fetchone()[0] == finished
        assert rate(restarted, cid, 'with_help').status_code == 200
        assert restarted.get('/api/outcomes').json()[0]['with_help'] == 1
        for invalid in (retell, 999999):
            assert restarted.post(f'/api/conversation/{invalid}/finish').status_code == 404


def test_only_latest_self_check_per_attempt_counts_after_restart(open_client):
    with open_client() as client:
        task = client.get("/api/conversation/tasks").json()[0]
        first = attempt(client, task)
        assert client.get("/api/outcomes").json() == []
        for choice in ("not_yet", "with_help", "with_help"):
            assert rate(client, first, choice).json() == {"outcome": choice}
        assert rate(client, attempt(client, task), "independent").status_code == 200

    with open_client() as restarted:
        assert restarted.get("/api/outcomes").json() == [
            {"task_id": task["id"], "title": task["title"],
             "independent": 1, "with_help": 1, "not_yet": 0},
        ]


def test_retell_is_not_a_startable_or_resumable_conversation(open_client):
    with open_client() as client:
        task_id = client.get('/api/session/plan').json()['retell_task_id']
        assert client.post('/api/conversation/start', json={'task_id': task_id}).status_code == 404
        retell = client.post('/api/session/retell').json()['attempt_id']
        assert client.post(f'/api/conversation/{retell}/turn', json={'text': 'はい'}).status_code == 404


def test_only_finished_conversations_with_learner_speech_can_be_rated(open_client):
    with open_client() as client:
        task = client.get("/api/conversation/tasks").json()[0]
        for invalid in (attempt(client, task, finish=False), attempt(client, task, None),
                        attempt(client, task, " \t　")):
            assert rate(client, invalid, "independent").status_code == 409
        retell = client.post("/api/session/retell").json()["attempt_id"]
        assert rate(client, retell, "independent").status_code == 404
        assert rate(client, 999999, "independent").status_code == 404
        assert rate(client, attempt(client, task), "mastered").status_code == 422
        assert client.get("/api/outcomes").json() == []


def test_hiding_a_scenario_excludes_its_history_and_blocks_edits(open_client):
    with open_client() as client:
        first, second = client.get("/api/conversation/tasks").json()[:2]
        hidden_attempt = attempt(client, first)
        assert rate(client, hidden_attempt, "with_help").status_code == 200
        assert rate(client, attempt(client, second), "not_yet").status_code == 200
        conn = client.app.state.conn
        with conn:
            conn.execute("UPDATE conversation_tasks SET hidden=1 WHERE id=?", (first["id"],))
        assert client.get("/api/outcomes").json() == [
            {"task_id": second["id"], "title": second["title"],
             "independent": 0, "with_help": 0, "not_yet": 1},
        ]
        assert rate(client, hidden_attempt, "independent").status_code == 404
