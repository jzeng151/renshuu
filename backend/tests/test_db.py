import sqlite3
from app.db import connect, init_db


def test_schema_creates_all_tables(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    names = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"vocab_items", "kanji_items", "components",
            "knowledge_state", "placement_sessions",
            "conversation_tasks", "attempts", "error_records",
            "fluency_metrics"} <= names


def test_knowledge_state_unique_per_direction(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    row = ("vocab", "1", "recognition", "{}", "2026-01-01T00:00:00+00:00", "Review", 1.0)
    conn.execute("INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability) VALUES (?,?,?,?,?,?,?)", row)
    try:
        conn.execute("INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability) VALUES (?,?,?,?,?,?,?)", row)
        assert False, "expected IntegrityError"
    except sqlite3.IntegrityError:
        pass


def test_v3_tables_exist(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    names = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"grammar_points", "sessions", "settings", "review_requests"} <= names
    # migration must add the hidden column on both fresh and existing DBs
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(conversation_tasks)")}
    assert "hidden" in cols
    # idempotent: running init twice must not raise
    init_db(conn)
    conn.close()


def test_vocab_reading_lookup_uses_index(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    plan = conn.execute(
        "EXPLAIN QUERY PLAN SELECT id FROM vocab_items v WHERE jlpt_level=5"
        " AND (SELECT COUNT(*) FROM vocab_items h WHERE h.reading=v.reading)=1"
    ).fetchall()
    assert any("idx_vocab_reading" in row["detail"] for row in plan)


def test_connection_usable_across_threads(tmp_path):
    import threading
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    errors = []

    def use():
        try:
            conn.execute("SELECT 1").fetchone()
        except Exception as e:  # pragma: no cover - failure path
            errors.append(e)

    t = threading.Thread(target=use)
    t.start(); t.join()
    assert errors == []
