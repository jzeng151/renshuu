import pytest

from app.db import connect, init_db
from app.engine import vocab_lessons
from app.engine.fsrs_scheduler import due_items, review_item
from app.engine.known_set import known_vocab_ids


@pytest.fixture()
def conn():
    c = connect(':memory:')
    init_db(c)
    c.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
              " VALUES ('改札','かいさつ','examination of tickets',2)")
    c.commit()
    yield c
    c.close()


STATION = {'goal': 'Find the ticket gate.', 'retell': 'Suggest a meeting place.', 'words': [
    {'expression': '改札', 'reading': 'かいさつ', 'meaning': 'ticket gate', 'level': 4,
     'example': '改札で会おう。', 'translation': 'Let’s meet at the ticket gate.'},
    {'expression': '終電', 'reading': 'しゅうでん', 'meaning': 'last train', 'level': 4,
     'example': '終電に間に合う？', 'translation': 'Will we catch the last train?'},
]}


def test_preview_reuses_imported_words_and_adds_practical_words_without_studying(conn):
    vocab_lessons.seed_words(conn, [STATION])
    first, targets = vocab_lessons.plan_lesson(conn, STATION)
    assert [word['expression'] for word in first['words']] == ['改札', '終電']
    assert first['words'][0]['id'] == 1
    assert first['words'][0]['meaning'] == 'ticket gate'
    assert first['words'][1]['translation'] == 'Will we catch the last train?'
    vocab_lessons.seed_words(conn, [STATION])
    assert vocab_lessons.plan_lesson(conn, STATION) == (first, targets)
    assert due_items(conn) == []
    assert not known_vocab_ids(conn)


def test_finish_schedules_recognition_and_recall_without_resetting_prior_progress(conn):
    vocab_lessons.seed_words(conn, [STATION])
    plan, _ = vocab_lessons.plan_lesson(conn, STATION)
    first, second = [w['id'] for w in plan['words']]
    review_item(conn, 'vocab', str(first), 'recognition', 4)
    vocab_lessons.complete_lesson(conn, STATION, [first, second])
    assert {(r['item_id'], r['direction']) for r in due_items(conn)} == {
        (str(first), 'production'), (str(second), 'recognition'), (str(second), 'production')}
    assert str(second) not in known_vocab_ids(conn)
    review_item(conn, 'vocab', str(second), 'production', 3)
    vocab_lessons.complete_lesson(conn, STATION, [first, second])
    assert all(r['item_id'] != str(second) or r['direction'] != 'production' for r in due_items(conn))
    plan, targets = vocab_lessons.plan_lesson(conn, STATION)
    assert not plan['words']
    assert [w['id'] for w in targets] == [first, second]


@pytest.mark.parametrize('ids', [[1, 9999], [1, 1], []])
def test_rejects_invalid_lesson_without_scheduling_anything(conn, ids):
    vocab_lessons.seed_words(conn, [STATION])
    with pytest.raises(ValueError, match='distinct words'):
        vocab_lessons.complete_lesson(conn, STATION, ids)
    assert due_items(conn) == []
