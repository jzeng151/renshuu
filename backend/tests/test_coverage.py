from app.db import connect, init_db
from app.engine.coverage import (
    CONVERSATION_MIN,
    INPUT_MIN,
    check_coverage,
    known_lemma_set,
)


def seed_known(conn, words):
    for i, (expr, reading) in enumerate(words, start=1):
        conn.execute(
            "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,3)",
            (expr, reading, "m"))
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',30)",
            (str(i),))
    conn.commit()


def test_known_lemma_set_lemmatizes_expressions(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_known(conn, [("映画", "えいが"), ("見ます", "みます")])
    lemmas = known_lemma_set(conn)
    assert "映画" in lemmas
    assert "見る" in lemmas


def test_coverage_tracks_changes_in_recognition_and_word_content():
    conn = connect(':memory:'); init_db(conn)
    seed_known(conn, [('映画', 'えいが')])
    assert '映画' in known_lemma_set(conn)
    conn.execute("UPDATE vocab_items SET expression='学校', reading='がっこう'")
    known = known_lemma_set(conn)
    assert '映画' not in known and '学校' in known
    conn.execute('UPDATE knowledge_state SET stability=0')
    assert not known_lemma_set(conn)
    conn.execute("UPDATE knowledge_state SET stability=30, item_id='1-invalid'")
    assert not known_lemma_set(conn)
    conn.close()


def test_check_coverage_thresholds():
    known = {"映画", "見る", "今日", "楽しい"}
    ok = check_coverage("今日映画を見ました", known, set(), CONVERSATION_MIN)
    assert ok["ratio"] == 1.0 and ok["passes"] and ok["unknown"] == []
    bad = check_coverage("今日オペラを見ました", known, set(), CONVERSATION_MIN)
    assert not bad["passes"] and "オペラ-opera" in bad["unknown"]
    allowed = check_coverage("今日オペラを見ました", known, {"オペラ-opera"}, CONVERSATION_MIN)
    assert allowed["passes"] and allowed["unknown"] == []


def test_listening_and_conversation_require_different_coverage():
    def passes(known_count, threshold):
        text = '映画。' * known_count + '学校。'
        return check_coverage(text, {'映画'}, set(), threshold)['passes']

    assert passes(19, CONVERSATION_MIN)
    assert not passes(18, CONVERSATION_MIN)
    assert passes(49, INPUT_MIN)
    assert not passes(48, INPUT_MIN)


def test_kana_written_known_words_pass(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_known(conn, [("お休み", "おやすみ"), ("今日", "きょう")])
    known = known_lemma_set(conn)
    result = check_coverage("今日はおやすみです", known, set(), CONVERSATION_MIN)
    assert result["passes"] and result["unknown"] == []
