import sqlite3
import pytest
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


def test_init_upgrades_review_check_without_replacing_schedules(tmp_path):
    conn = connect(tmp_path / "t.db")
    conn.executescript("""
        CREATE TABLE knowledge_state(
          id INTEGER PRIMARY KEY,
          item_type TEXT NOT NULL CHECK(item_type IN ('vocab','kanji','grammar','component')),
          item_id TEXT NOT NULL,
          direction TEXT NOT NULL CHECK(direction IN ('recognition','production')),
          card_json TEXT NOT NULL,
          due TEXT NOT NULL,
          state TEXT NOT NULL,
          stability REAL NOT NULL,
          UNIQUE(item_type, item_id, direction)
        );
        CREATE INDEX idx_ks_due ON knowledge_state(due);
    """)
    insert = "INSERT INTO knowledge_state VALUES (?,?,?,?,?,?,?,?)"
    old = (42, "vocab", "7", "production", '{"card_id":123}',
           "2026-05-01T00:00:00+00:00", "Review", 13.5)
    conn.execute(insert, old)
    conn.commit()

    init_db(conn)
    new = (43, "correction", "7", "production", '{"card_id":456}',
           "2026-05-02T00:00:00+00:00", "Learning", 0.0)
    conn.execute(insert, new)
    conn.commit()
    init_db(conn)

    rows = conn.execute("SELECT * FROM knowledge_state ORDER BY id")
    assert [tuple(r) for r in rows] == [old, new]
    assert "idx_ks_due" in {r["name"] for r in conn.execute("PRAGMA index_list(knowledge_state)")}
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, (44, *new[1:]))  # duplicate review key
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, (44, "unknown", *new[2:]))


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
