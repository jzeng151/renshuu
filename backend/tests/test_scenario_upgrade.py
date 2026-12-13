import httpx
from fastapi.testclient import TestClient

from app.db import connect, init_db
from app.engine.scenarios import RETELL_TITLE
from app.main import create_app
from app.speech.llm import LLMClient

ORIGINAL = ("週末の予定", "好きな食べ物", "コンビニで買い物", "道を聞く", "会議の日程調整", "電話の取り次ぎ")
NEW_LESSONS = {
    "レストランで注文する": ("おすすめ", "定食", "少なめ", "お会計", "別々", "クレジットカード"),
    "駅で乗り換えを聞く": ("駅員", "切符", "何番線", "快速", "乗り換え", "直通"),
    "ホテルでチェックイン": ("チェックイン", "予約", "予約番号", "朝食", "チェックアウト", "荷物"),
    "忘れ物を探してもらう": ("忘れ物", "財布", "届いていませんか", "黒い", "革", "中身"),
}


def test_restart_adds_playable_lessons_without_replacing_old_tasks_or_attempts(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    monkeypatch.setenv("APP_DB", str(path))
    conn = connect(path)
    init_db(conn)
    conn.executemany(
        "INSERT INTO conversation_tasks(id,title,register,task_type,persona,opening,fallback_lines,hidden)"
        " VALUES (?,?,'polite','info_gap','custom persona','custom opening','[]',?)",
        [(i, title, title == RETELL_TITLE) for i, title in enumerate((*ORIGINAL, RETELL_TITLE, "自由練習"), 1)])
    conn.executemany("INSERT INTO attempts(task_id,started_at) VALUES (?, '2026-01-01')", [(1,), (7,), (8,)])
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                 " VALUES ('切符','きっぷ','my ticket',5)")
    conn.commit()
    original_tasks = conn.execute("SELECT * FROM conversation_tasks ORDER BY id").fetchall()
    attempts = conn.execute("SELECT * FROM attempts ORDER BY id").fetchall()
    conn.close()

    with TestClient(create_app()) as client:
        tasks = client.get('/api/conversation/tasks').json()
        ids = {t['title']: t['id'] for t in tasks}
        assert set(ids) == {*ORIGINAL, *NEW_LESSONS, '自由練習'}
        assert len(tasks) == len(ids)
        for title, expressions in NEW_LESSONS.items():
            task_id = ids[title]
            for batch in (expressions[:3], expressions[3:]):
                plan = client.get('/api/session/plan', params={'task_id': task_id}).json()
                assert plan['retell_task_id'] == 7
                assert plan['conversation']['task']['register'] == 'polite'
                words = plan['lesson']['words']
                assert tuple(w['expression'] for w in words) == batch
                target_ids = [w['id'] for w in words]
                assert [t['id'] for t in plan['conversation']['targets']] == target_ids
                client.post('/api/lessons/vocab/complete', json={
                    'task_id': task_id, 'target_ids': target_ids}).raise_for_status()

    def offline(request):
        raise httpx.ConnectError('offline')

    app = create_app(llm=LLMClient(transport=httpx.MockTransport(offline)))
    with TestClient(app) as client:
        assert sorted(client.get('/api/conversation/tasks').json(), key=lambda t: t['id']) == sorted(
            tasks, key=lambda t: t['id'])
        conn = app.state.conn
        assert conn.execute("SELECT * FROM conversation_tasks WHERE id<=8 ORDER BY id").fetchall() == original_tasks
        assert conn.execute("SELECT * FROM attempts ORDER BY id").fetchall() == attempts
        assert conn.execute("SELECT COUNT(*) FROM conversation_tasks WHERE hidden=1").fetchone()[0] == 1
        assert client.get('/api/items/vocab/1').json()['meaning'] == 'my ticket'
        start = client.post('/api/conversation/start', json={'task_id': ids['自由練習']}).json()
        cid = start['conversation_id']
        reply = client.post(f'/api/conversation/{cid}/turn', json={'text': 'こんにちは'}).json()
        assert reply['fallback'] and reply['text'].strip()
        for title in NEW_LESSONS:
            plan = client.get('/api/session/plan', params={'task_id': ids[title]}).json()
            assert plan['lesson']['words'] == []
