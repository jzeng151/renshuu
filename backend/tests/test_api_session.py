import pytest
from app.db import connect, init_db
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


@pytest.fixture()
def learner(tmp_path, monkeypatch):
    from app.main import create_app
    path = tmp_path / "before-lessons.db"
    monkeypatch.setenv("APP_DB", str(path))
    conn = connect(path)
    init_db(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                 " VALUES ('あちら','あちら','this way (polite)',5)")
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                 " VALUES ('改札','かいさつ','examination of tickets',2)")
    conn.commit()
    conn.close()
    with TestClient(create_app()) as client:
        yield client


def test_chosen_scenario_previews_its_words_without_touching_progress(learner):
    tasks = learner.get('/api/conversation/tasks').json()
    store = next(t for t in tasks if t['title'] == 'コンビニで買い物')
    plan = learner.get('/api/session/plan', params={'task_id': store['id']}).json()
    assert plan['conversation']['task']['id'] == store['id']
    words = plan['lesson']['words']
    assert [w['expression'] for w in words] == ['コンビニ', 'レジ袋', 'レシート']
    assert plan['conversation']['targets'][1]['romaji'] == 'rejibukuro'
    assert [t['id'] for t in plan['conversation']['targets']] == [w['id'] for w in words]
    assert plan['lesson']['goal'] and plan['lesson']['retell']
    assert learner.get('/api/reviews/due').json() == []
    assert learner.get('/api/dashboard').json()['known_vocab'] == 0
    assert learner.get('/api/session/plan?task_id=9999').status_code == 404
    assert learner.get('/api/session/plan', params={'task_id': plan['retell_task_id']}).status_code == 404


def test_upgrading_deck_corrects_directions_glosses(learner):
    assert learner.get('/api/items/vocab/1').json()['meaning'] == 'over there; that way (polite)'
    assert 'ticket gate' in learner.get('/api/items/vocab/2').json()['meaning']


def test_session_saves_words_and_reuses_them_for_input_even_with_no_known_words(learner):
    path = '/api/lessons/vocab/complete'
    tasks = learner.get('/api/conversation/tasks').json()
    store = next(t for t in tasks if t['title'] == 'コンビニで買い物')
    params = {'task_id': store['id']}
    assert learner.post(path, json={**params, 'target_ids': [1]}).status_code == 422
    assert learner.get('/api/reviews/due').json() == []
    lesson = learner.get('/api/session/plan', params=params).json()['lesson']
    ids = [w['id'] for w in lesson['words']]
    selection = {**params, 'target_ids': ids}
    assert learner.post(path, json=selection).status_code == 200
    assert learner.post(path, json=selection).status_code == 200
    assert len(learner.get('/api/reviews/due').json()) == 6
    assert learner.get('/api/dashboard').json()['known_vocab'] == 0
    passage = learner.post('/api/session/input', json=selection).json()
    assert passage['source'] == 'examples'
    assert all(w['example'] in passage['text'] for w in lesson['words'])
    next_batch = learner.get('/api/session/plan', params=params).json()['lesson']['words']
    assert len(next_batch) == 3 and all(w['id'] not in ids for w in next_batch)
    assert learner.post('/api/session/input', json={**params, 'target_ids': [1]}).status_code == 422
    assert learner.post('/api/session/input').json()['text'] is None


def test_completed_scenario_still_targets_its_own_words_not_unrelated_learned_items(learner):
    tasks = learner.get('/api/conversation/tasks').json()
    task_id = next(t['id'] for t in tasks if t['title'] == '道を聞く')
    url = f'/api/session/plan?task_id={task_id}'
    other_task = next(t['id'] for t in tasks if t['title'] == 'コンビニで買い物')
    other = learner.get(f'/api/session/plan?task_id={other_task}').json()['lesson']['words'][0]
    learner.post('/api/lessons/vocab/complete', json={
        'task_id': other_task, 'target_ids': [other['id']]}).raise_for_status()
    learned = []
    for _ in range(2):
        words = learner.get(url).json()['lesson']['words']
        ids = [w['id'] for w in words]
        learned.extend(ids)
        assert learner.post('/api/lessons/vocab/complete', json={
            'task_id': task_id, 'target_ids': ids}).is_success
    conn = learner.app.state.conn
    with conn:
        conn.executemany("UPDATE knowledge_state SET due=? WHERE item_type='vocab'"
                         " AND direction='production' AND item_id=?",
                         [(f'2020-01-0{i}', str(word))
                          for i, word in enumerate([other['id'], *reversed(learned)], 1)])
    plan = learner.get(url).json()
    assert not plan['lesson']['words']
    repeat = [t['id'] for t in plan['conversation']['targets']]
    assert repeat == learned[::-1][:3]
    assert learner.post('/api/session/input', json={
        'task_id': task_id, 'target_ids': repeat}).json()['source'] == 'examples'


def test_partial_lesson_uses_studied_words_to_fill_practice(learner):
    tasks = learner.get('/api/conversation/tasks').json()
    task_id = next(t['id'] for t in tasks if t['title'] == '道を聞く')
    url = f'/api/session/plan?task_id={task_id}'
    first = learner.get(url).json()['lesson']['words']
    for count in (3, 1):
        words = learner.get(url).json()['lesson']['words']
        ids = [w['id'] for w in words[:count]]
        learner.post('/api/lessons/vocab/complete', json={
            'task_id': task_id, 'target_ids': ids}).raise_for_status()
    second = learner.get(url).json()
    assert len(second['lesson']['words']) == 2
    assert [w['id'] for w in second['lesson']['previous']] == [w['id'] for w in first]
    targets = second['conversation']['targets']
    assert len({t['id'] for t in targets}) == 3
    assert targets[-1]['id'] == first[0]['id']
    assert [t['id'] for t in targets[:2]] == [w['id'] for w in second['lesson']['words']]


def test_plan_due_count_includes_the_whole_backlog(client):
    conn = client.app.state.conn
    with conn:
        conn.executemany(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}',?,'Learning',0)",
            [(str(i), '2020-01-01') for i in range(501)] + [('later', '9999-01-01')])
    assert client.get('/api/session/plan').json()['srs']['due_count'] == 501


def test_priority_recall_precedes_older_cards_even_with_small_queue_limit(learner):
    tasks = learner.get('/api/conversation/tasks').json()
    task_id = next(t['id'] for t in tasks if t['title'] == '道を聞く')
    words = learner.get(f'/api/session/plan?task_id={task_id}').json()['lesson']['words']
    ids = [w['id'] for w in words]
    learner.post('/api/lessons/vocab/complete', json={
        'task_id': task_id, 'target_ids': ids}).raise_for_status()
    [priority] = learner.get('/api/reviews/due', params={'limit': 1, 'recall': ids[-1]}).json()
    assert priority['item_id'] == str(ids[-1]) and priority['direction'] == 'production'
    learner.post('/api/reviews/answer', json={**priority, 'rating': 4}).raise_for_status()
    [normal] = learner.get('/api/reviews/due', params={'limit': 1, 'recall': ids[-1]}).json()
    assert normal['item_id'] == str(ids[0]) and normal['direction'] == 'recognition'
