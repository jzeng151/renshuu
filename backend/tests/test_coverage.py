from app.db import connect, init_db
from app.engine.coverage import known_lemma_set, check_coverage, INPUT_MIN, CONVERSATION_MIN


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
    assert "見る" in lemmas  # normalized to citation form


def test_check_coverage_thresholds():
    known = {"映画", "見る", "今日", "楽しい"}
    ok = check_coverage("今日映画を見ました", known, set(), CONVERSATION_MIN)
    assert ok["ratio"] == 1.0 and ok["passes"] and ok["unknown"] == []
    bad = check_coverage("今日オペラを見ました", known, set(), CONVERSATION_MIN)
    assert not bad["passes"] and "オペラ-opera" in bad["unknown"]
    # declared new items are allowed (unidic-lite's citation form for this
    # loanword is "オペラ-opera", not bare "オペラ")
    allowed = check_coverage("今日オペラを見ました", known, {"オペラ-opera"}, CONVERSATION_MIN)
    assert allowed["passes"] and allowed["unknown"] == []


def test_thresholds_are_spec_values():
    assert INPUT_MIN == 0.98 and CONVERSATION_MIN == 0.95


def test_kana_written_known_words_pass(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_known(conn, [("お休み", "おやすみ"), ("今日", "きょう")])
    known = known_lemma_set(conn)
    result = check_coverage("今日はおやすみです", known, set(), CONVERSATION_MIN)
    assert result["passes"] and result["unknown"] == []
