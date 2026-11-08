from app.db import connect, init_db
from app.engine.known_set import known_vocab_ids, KNOWN_STABILITY_DAYS


def insert_state(conn, item_id, state, stability):
    conn.execute(
        "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
        " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00',?,?)",
        (item_id, state, stability))


def test_known_requires_review_state_and_stability(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    insert_state(conn, "1", "Review", KNOWN_STABILITY_DAYS + 1)   # known
    insert_state(conn, "2", "Review", KNOWN_STABILITY_DAYS - 5)   # too fragile
    insert_state(conn, "3", "Learning", KNOWN_STABILITY_DAYS + 9) # wrong state
    assert known_vocab_ids(conn) == {"1"}


def test_known_excludes_other_types_directions_and_includes_boundary(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    insert_state(conn, "1", "Review", KNOWN_STABILITY_DAYS)  # boundary: included
    conn.execute(
        "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
        " VALUES ('kanji','2','recognition','{}','2026-01-01T00:00:00+00:00','Review',?)",
        (KNOWN_STABILITY_DAYS + 9,))
    conn.execute(
        "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
        " VALUES ('vocab','3','production','{}','2026-01-01T00:00:00+00:00','Review',?)",
        (KNOWN_STABILITY_DAYS + 9,))
    assert known_vocab_ids(conn) == {"1"}
