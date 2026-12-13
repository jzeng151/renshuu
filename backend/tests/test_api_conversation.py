import json
import httpx
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DB", str(tmp_path / "api.db"))
    from app.main import create_app
    from app.speech.llm import LLMClient
    def handler(request):
        return httpx.Response(200, json={"message": {"content": "そうですか。"}})
    app = create_app(llm=LLMClient(base_url="http://test",
                                   transport=httpx.MockTransport(handler)))
    with TestClient(app) as c:
        # seed "そう" as known so the mocked LLM reply ("そうですか。") clears
        # the coverage gate instead of falling back (fugashi tags そう as a
        # content-word adverb; an empty known set would reject any reply).
        conn = app.state.conn
        conn.execute(
            "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,5)",
            ("そう", "そう", "that way"))
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',30)",
            (str(conn.execute("SELECT id FROM vocab_items WHERE expression='そう'").fetchone()["id"]),))
        conn.commit()
        yield c


def test_tasks_listed_and_conversation_flow(client):
    tasks = client.get("/api/conversation/tasks").json()
    assert len(tasks) == 10
    assert {t["register"] for t in tasks} == {"casual", "polite", "keigo"}
    r = client.post("/api/conversation/start", json={"task_id": tasks[0]["id"]})
    assert r.status_code == 200
    convo = r.json()
    assert convo["opening"] and convo["conversation_id"]
    r = client.post(f"/api/conversation/{convo['conversation_id']}/turn",
                    json={"text": "こんにちは"})
    assert r.status_code == 200
    body = r.json()
    assert body["text"] == "そうですか。" and body["fallback"] is False
    r = client.post(f"/api/conversation/{convo['conversation_id']}/finish")
    assert r.status_code == 200
    assert r.json()["attempt_id"]


def test_turn_on_unknown_conversation_404(client):
    r = client.post("/api/conversation/999/turn", json={"text": "hi"})
    assert r.status_code == 404


def test_only_accepted_corrections_can_be_recalled_and_rated(tmp_path, monkeypatch):
    from app.main import create_app
    from app.speech.llm import LLMClient
    monkeypatch.setenv("APP_DB", str(tmp_path / "practice.db"))
    correction = {"type": "grammar", "learner_form": "電車を乗る",
                  "corrected_form": "電車に乗る", "note": "乗り物には「に」を使います。"}

    def handler(request):
        if "format" not in json.loads(request.content):
            raise httpx.ConnectError("offline")
        result = json.dumps({"errors": [correction], "register_ok": True})
        return httpx.Response(200, json={"message": {"content": result}})

    with TestClient(create_app(llm=LLMClient(transport=httpx.MockTransport(handler)))) as c:
        task = next(t for t in c.get('/api/conversation/tasks').json() if t['title'] == '道を聞く')
        cid = c.post('/api/conversation/start', json={'task_id': task['id']}).json()['conversation_id']
        c.post(f'/api/conversation/{cid}/turn', json={'text': '電車を乗る'}).raise_for_status()
        aid = c.post(f'/api/conversation/{cid}/finish').json()['attempt_id']
        error = c.post(f'/api/attempts/{aid}/grade').json()['errors'][0]
        path = f"/api/items/correction/{error['id']}"
        answer = {'item_type': 'correction', 'item_id': str(error['id']),
                  'direction': 'production', 'rating': 3, 'request_id': 'grammar-retry'}
        assert c.get(path).status_code == 404
        assert c.post('/api/reviews/answer', json=answer).status_code == 404
        for _ in range(2):
            c.post('/api/errors/accept', json={'error_id': error['id']}).raise_for_status()
        [due] = c.get('/api/reviews/due').json()
        assert due['item_type'] == 'correction' and due['item_id'] == answer['item_id']
        detail = c.get(path).json()
        assert detail['corrected_form'] == '電車に乗る' and detail['scene'] == '道を聞く'
        invalid = {**answer, 'direction': 'recognition'}
        assert c.post('/api/reviews/answer', json=invalid).status_code == 422
        c.post('/api/reviews/answer', json=answer).raise_for_status()
        assert c.get('/api/reviews/due').json() == []
