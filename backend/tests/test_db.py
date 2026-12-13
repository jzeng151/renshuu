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
    insert = ("INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
              " VALUES (?,?,?,?,?,?,?)")
    conn.execute(insert, row)
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        conn.execute(insert, row)
    conn.execute(insert, (*row[:2], "production", *row[3:]))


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
        conn.execute(insert, (44, *new[1:]))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(insert, (44, "unknown", *new[2:]))


def test_v3_tables_exist(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    names = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"grammar_points", "sessions", "settings", "review_requests"} <= names
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(conversation_tasks)")}
    assert "hidden" in cols
    init_db(conn)
    conn.close()


def test_vocab_reading_has_a_lookup_index(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    indexed = conn.execute("""
        SELECT cols.name FROM pragma_index_list('vocab_items') AS indexes
        JOIN pragma_index_info(indexes.name) AS cols WHERE cols.seqno=0
    """)
    assert "reading" in {row[0] for row in indexed}


def test_connection_usable_across_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    conn = connect(tmp_path / "t.db")
    init_db(conn)
    with ThreadPoolExecutor(max_workers=1) as pool:
        assert pool.submit(lambda: conn.execute("SELECT 1").fetchone()[0]).result() == 1
    conn.close()
