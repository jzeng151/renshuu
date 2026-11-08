from datetime import datetime, timedelta, timezone
from app.db import connect, init_db
from app.engine.fsrs_scheduler import review_item, due_items

NOW = datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc)


def make_conn(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    return conn


def test_review_creates_row_and_advances_due(tmp_path):
    conn = make_conn(tmp_path)
    st = review_item(conn, "vocab", "1", "recognition", rating=3, now=NOW)
    assert st["state"] in ("Learning", "Review")
    row = conn.execute("SELECT * FROM knowledge_state").fetchone()
    assert row["item_id"] == "1"
    assert datetime.fromisoformat(row["due"]) > NOW


def test_review_request_id_makes_retries_idempotent(tmp_path):
    conn = make_conn(tmp_path)
    first = review_item(conn, "vocab", "1", "recognition", 3,
                        now=NOW, request_id="answer-1")
    duplicate = review_item(conn, "vocab", "1", "recognition", 3,
                            now=NOW + timedelta(days=1), request_id="answer-1")
    assert duplicate == first
    assert conn.execute("SELECT COUNT(*) FROM review_requests").fetchone()[0] == 1
    assert conn.execute("SELECT due FROM knowledge_state").fetchone()[0] == first["due"]


def test_review_request_id_cannot_be_reused_for_another_answer(tmp_path):
    conn = make_conn(tmp_path)
    review_item(conn, "vocab", "1", "recognition", 3, now=NOW, request_id="answer-1")
    try:
        review_item(conn, "vocab", "1", "recognition", 4,
                    now=NOW, request_id="answer-1")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_due_items_returns_only_due(tmp_path):
    conn = make_conn(tmp_path)
    review_item(conn, "vocab", "1", "recognition", rating=3, now=NOW - timedelta(days=90))
    review_item(conn, "vocab", "2", "recognition", rating=3, now=NOW)
    due = due_items(conn, limit=10, now=NOW + timedelta(minutes=30))
    ids = [d["item_id"] for d in due]
    assert "1" in ids


def test_repeated_good_reviews_grow_stability(tmp_path):
    conn = make_conn(tmp_path)
    t = NOW
    last = 0.0
    for _ in range(4):
        st = review_item(conn, "vocab", "9", "recognition", rating=3, now=t)
        assert st["stability"] >= last
        last = st["stability"]
        t = datetime.fromisoformat(st["due"]) + timedelta(hours=1)


def test_again_rating_enters_relearning(tmp_path):
    conn = make_conn(tmp_path)
    t = NOW
    for _ in range(3):
        st = review_item(conn, "vocab", "7", "recognition", rating=3, now=t)
        t = datetime.fromisoformat(st["due"]) + timedelta(hours=1)
    st = review_item(conn, "vocab", "7", "recognition", rating=1, now=t)
    assert st["state"] == "Relearning"
    assert datetime.fromisoformat(st["due"]) > t


def test_due_items_excludes_not_due_orders_and_limits(tmp_path):
    conn = make_conn(tmp_path)
    review_item(conn, "vocab", "a", "recognition", rating=3, now=NOW - timedelta(days=90))
    review_item(conn, "vocab", "b", "recognition", rating=3, now=NOW - timedelta(days=60))
    review_item(conn, "vocab", "c", "recognition", rating=3, now=NOW - timedelta(days=30))
    review_item(conn, "vocab", "d", "recognition", rating=3, now=NOW)
    at = NOW + timedelta(minutes=1)
    assert [d["item_id"] for d in due_items(conn, limit=10, now=at)] == ["a", "b", "c"]
    assert [d["item_id"] for d in due_items(conn, limit=2, now=at)] == ["a", "b"]


def test_due_items_rejects_naive_now(tmp_path):
    conn = make_conn(tmp_path)
    try:
        due_items(conn, now=datetime(2026, 7, 21, 12, 0))
        assert False, "expected ValueError"
    except ValueError:
        pass
