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


def test_conditionals_have_distinct_uses_and_examples_on_existing_decks(tmp_path, monkeypatch):
    import json
    from app.db import connect, init_db
    from app.main import create_app
    path = tmp_path / 'previous.db'
    monkeypatch.setenv('APP_DB', str(path))
    conn = connect(path)
    init_db(conn)
    conn.execute('INSERT INTO grammar_points VALUES (42, ?, 4, ?, ?)', (
        '条件 〜たら・〜ば・〜と・〜なら', 'The four conditionals and their ranges.',
        json.dumps(['安ければ買う。', '春になると暖かい。'], ensure_ascii=False)))
    conn.execute("INSERT INTO grammar_points VALUES (43, '可能形', 4, 'my own notes', '[]')")
    conn.commit()
    conn.close()
    for _ in range(2):
        with TestClient(create_app()) as c:
            point = c.get('/api/items/grammar/42').json()
            assert all(pattern in point['explanation'] for pattern in ('たら', 'ば', 'と', 'なら'))
            assert len(point['examples']) == 4
            assert c.get('/api/items/grammar/43').json()['explanation'] == 'my own notes'
            assert any(p['jlpt_level'] == 3 for p in c.get('/api/grammar').json())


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
