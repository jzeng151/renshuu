import pytest
from fastapi.testclient import TestClient

from app.db import connect, init_db
from app.main import create_app


@pytest.fixture()
def deck(tmp_path, monkeypatch):
    path = tmp_path / 'deck.db'
    monkeypatch.setenv('APP_DB', str(path))
    conn = connect(path)
    init_db(conn)
    with conn:
        conn.executemany(
            'INSERT INTO vocab_items(expression, reading, meaning, jlpt_level) VALUES (?,?,?,?)',
            [('踏む', 'ふむ', 'to step on', 4), ('～区', '～く', 'district suffix', 4),
             ('会う', 'あう', 'to meet', 5), ('苦い', 'にがい', 'bitter', 4),
             ('やはり; やっぱり', 'やはり; やっぱり', 'as expected', 4),
             ('沸く', 'わく', 'to boil', 4), ('意見', 'いけん', 'opinion', 4),
             ('かまう', '', 'to mind', 4)])
    conn.close()
    return path


def test_preview_is_stable_and_only_offers_speakable_words_from_the_requested_deck(deck):
    with TestClient(create_app()) as client:
        preview = client.get('/api/lessons/deck?level=4')
        assert preview.status_code == 200
        assert preview.json() == client.get('/api/lessons/deck?level=4').json()
        assert preview.json()['remaining'] == 4
        words = preview.json()['words']
        assert [w['expression'] for w in words] == ['踏む', '苦い', '沸く']
        assert words[0]['reading'] == 'ふむ' and words[0]['meaning'] == 'to step on'
        assert client.get('/api/lessons/deck?level=1').json() == {'remaining': 0, 'words': []}
        assert client.get('/api/lessons/deck?level=6').status_code == 422
        assert client.get('/api/reviews/due').json() == []
        assert client.get('/api/dashboard').json()['known_vocab'] == 0


def test_affixes_with_plain_kana_readings_do_not_become_standalone_cards(deck):
    conn = connect(deck)
    with conn:
        conn.executemany("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                         " VALUES ('不',?,'un(~), non(~), negative prefix',3)", [('ふ',), ('ぶ',)])
        conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                     " VALUES ('ちゃん','ちゃん','familiar suffix',3)")
        conn.executemany('INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,3)',
                         [('旧', 'きゅう', 'ex-'), ('超', 'ちょう', 'super-, ultra-, hyper-'),
                          ('気味', 'きみ', '-like, -looking, -looked')])
    conn.close()
    with TestClient(create_app()) as client:
        assert client.get('/api/lessons/deck?level=3').json() == {'remaining': 0, 'words': []}


def test_isolated_deck_uses_whole_words_and_cues_do_not_give_away_the_answer(deck):
    conn = connect(deck)
    with conn:
        conn.executemany('INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,2)',
                         [('半', 'はん', 'half (e.g., にじはん | half-past two)'),
                          ('運動', 'うんどうする', 'exercise'), ('刷る', 'する', 'to print'),
                          ('過剰', 'かじょう', 'excess, over-')])
    conn.close()
    with TestClient(create_app()) as client:
        plan = client.get('/api/lessons/deck?level=2').json()
        assert [w['expression'] for w in plan['words']] == ['半', '刷る', '過剰']
        half = plan['words'][0]
        assert 'はん' not in half['meaning'] and 'half-past' in half['meaning']
        assert client.get(f"/api/items/vocab/{half['id']}").json()['meaning'] == half['meaning']


def test_color_prompts_identify_the_form_and_other_ambiguous_glosses_wait_for_context(deck):
    conn = connect(deck)
    with conn:
        conn.executemany('INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,?)',
                         [('青', 'あお', 'blue', 5), ('青い', 'あおい', 'blue', 5),
                          ('明日', 'あした', 'tomorrow', 5), ('明日', 'あす', 'tomorrow', 3),
                          ('赤', 'あか', 'my note for red', 5)])
    conn.close()
    with TestClient(create_app()) as client:
        plan = client.get('/api/lessons/deck?level=5').json()
        assert plan['remaining'] == 4
        _, noun, adjective = plan['words']
        assert noun['meaning'] == 'blue (noun)'
        assert adjective['meaning'] == 'blue (i-adjective)'
        for word in (noun, adjective):
            assert client.get(f"/api/items/vocab/{word['id']}").json()['meaning'] == word['meaning']
        assert client.get('/api/items/vocab/13').json()['meaning'] == 'my note for red'
        assert client.get('/api/lessons/deck?level=3').json()['remaining'] == 0


def test_duplicate_detection_uses_the_prompt_shown_after_disambiguation(deck):
    conn = connect(deck)
    with conn:
        conn.executemany('INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,?)',
                         [('青', 'あお', 'blue', 3), ('青色', 'あおいろ', 'Blue (noun)', 2)])
    conn.close()
    app = create_app()
    with TestClient(app) as client:
        for level in (2, 3):
            assert client.get(f'/api/lessons/deck?level={level}').json()['words'] == []

        conn = app.state.conn
        with conn:
            conn.execute("UPDATE vocab_items SET meaning='blue hue' WHERE expression='青色'")
        preview = client.get('/api/lessons/deck?level=3').json()
        assert [word['meaning'] for word in preview['words']] == ['blue (noun)']
        selected_id = preview['words'][0]['id']
        with conn:
            conn.execute("UPDATE vocab_items SET meaning='  BLUE HUE  ' WHERE id=?", (selected_id,))
        assert client.get('/api/lessons/deck?level=3').json()['remaining'] == 0
        response = client.post('/api/lessons/deck/complete', json={'level': 3, 'target_ids': [selected_id]})
        assert response.status_code == 422
        assert client.get('/api/reviews/due').json() == []


def test_only_explicit_completion_advances_the_deck_and_retries_preserve_schedules(deck):
    url = '/api/lessons/deck?level=4'
    finish = '/api/lessons/deck/complete'
    with TestClient(create_app()) as client:
        ids = [w['id'] for w in client.get(url).json()['words']]
        first = str(ids[0])
        client.post('/api/reviews/answer', json={'item_type': 'vocab', 'item_id': first,
                    'direction': 'recognition', 'rating': 4}).raise_for_status()
        for invalid in ([ids[0], 2], [ids[0], 3], [ids[0], 999], ids[:1] * 2, [], [*ids, 7]):
            assert client.post(finish, json={'level': 4, 'target_ids': invalid}).status_code == 422
        assert client.get('/api/reviews/due').json() == []
        body = {'level': 4, 'target_ids': ids}
        client.post(finish, json=body).raise_for_status()
        due = client.get('/api/reviews/due').json()
        assert len(due) == 5
        assert {r['item_id'] for r in due if r['direction'] == 'production'} == set(map(str, ids))
        recall = next(r for r in due if r['item_id'] == first)
        client.post('/api/reviews/answer', json={**recall, 'rating': 4}).raise_for_status()

    with TestClient(create_app()) as client:
        client.post(finish, json=body).raise_for_status()
        assert client.get('/api/reviews/due').json() == [r for r in due if r != recall]
        last = client.get(url).json()
        assert last['remaining'] == 1 and last['words'][0]['expression'] == '意見'
        client.post(finish, json={'level': 4, 'target_ids': [last['words'][0]['id']]}).raise_for_status()
        assert client.get(url).json() == {'remaining': 0, 'words': []}
