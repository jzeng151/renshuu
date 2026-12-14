from datetime import UTC, datetime

import pytest

from app.db import connect, init_db
from app.engine.composer import pick_register, pick_task, select_targets
from app.engine.scenarios import seed_retell_task, seed_scenarios

NOW = datetime(2026, 8, 5, 12, 0, tzinfo=UTC)


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    seed_scenarios(c)
    seed_retell_task(c)
    yield c
    c.close()


def _attempt(conn, register, started="2026-08-04T09:00:00+00:00"):
    tid = conn.execute("SELECT id FROM conversation_tasks WHERE register=? AND hidden=0",
                       (register,)).fetchone()["id"]
    conn.execute("INSERT INTO attempts(task_id, started_at) VALUES (?,?)", (tid, started))
    conn.commit()


def test_empty_week_picks_biggest_share(conn):
    assert pick_register(conn, now=NOW) == "polite"


def test_deficit_register_wins(conn):
    for _ in range(4):
        _attempt(conn, "polite")
    _attempt(conn, "casual")
    assert pick_register(conn, now=NOW) == "keigo"


def test_last_week_attempts_ignored(conn):
    _attempt(conn, "keigo", started="2026-07-20T09:00:00+00:00")
    assert pick_register(conn, now=NOW) == "polite"


def test_week_boundary_uses_user_timezone(conn):
    _attempt(conn, "polite", started="2026-08-03T03:00:00+00:00")
    _attempt(conn, "casual", started="2026-08-03T05:00:00+00:00")
    assert pick_register(conn, now=datetime(2026, 8, 3, 6, tzinfo=UTC)) == "polite"


def test_pick_task_matches_register_and_skips_hidden(conn):
    t = pick_task(conn, "casual")
    assert t["register"] == "casual" and "リテリング" not in t["title"]


def test_targets_fumbled_first_then_recent(conn):
    for expr in ["水", "犬", "本"]:
        conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                     " VALUES (?,?,?,5)", (expr, expr, "m"))
    for vid, direction, due in [(1, "recognition", "2026-09-01T00:00:00+00:00"),
                                (2, "recognition", "2026-09-01T00:00:00+00:00"),
                                (3, "production", "2026-08-01T00:00:00+00:00")]:
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,?,'{}',?, 'Review', 30)", (str(vid), direction, due))
    conn.commit()
    targets = select_targets(conn, n=2, now=NOW)
    assert targets[0]["expression"] == "本"
    assert targets[1]["expression"] == "犬"
