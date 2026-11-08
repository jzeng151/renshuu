import json
from datetime import datetime, timedelta, timezone
from app.db import connect, init_db
from app.engine import placement
from app.engine.known_set import known_vocab_ids
from app.engine.fsrs_scheduler import review_item

NOW = datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc)


def seed_vocab(conn, per_level=10):
    i = 0
    for level in (5, 4, 3, 2, 1):
        for j in range(per_level):
            i += 1
            conn.execute(
                "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,?)",
                (f"w{i}", f"r{i}", f"m{i}", level))
    conn.commit()


def respond(conn, sid, item, index, known):
    choice = item["correct_choice"] if known and not item["pseudo"] else (0 if known else None)
    return placement.answer(conn, sid, index, known, choice)


def test_start_builds_sampled_session(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    real = [it for it in items if not it["pseudo"]]
    pseudo = [it for it in items if it["pseudo"]]
    assert len(real) == 25 and len(pseudo) == 10
    assert all("reading" in it and "choices" in it for it in items)


def test_finish_bulk_marks_high_ratio_levels(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for idx, it in enumerate(items):
        yes = (not it["pseudo"]) and it["level"] in (5, 4)
        respond(conn, sid, it, idx, yes)
    result = placement.finish_session(conn, sid, now=NOW)
    assert result["status"] == "finished"
    assert result["per_level"][5]["ratio"] == 1.0
    known = known_vocab_ids(conn)
    n5_ids = {str(r["id"]) for r in conn.execute("SELECT id FROM vocab_items WHERE jlpt_level=5")}
    assert n5_ids <= known          # whole level bulk-marked
    n1_ids = {str(r["id"]) for r in conn.execute("SELECT id FROM vocab_items WHERE jlpt_level=1")}
    assert not (n1_ids & known)     # untouched level stays unknown


def test_pseudoword_overclaim_is_inflated_and_seeds_nothing(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, True)
    result = placement.finish_session(conn, sid, now=NOW)
    assert result["status"] == "inflated" and result["pseudo_claims"] == 10
    assert known_vocab_ids(conn) == set()


def test_sixty_items_per_level_remains_available(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn, per_level=65)
    _, items = placement.start_session(conn, per_level=60, seed=42)
    assert len([item for item in items if not item["pseudo"]]) == 300


def test_finish_session_is_single_shot(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, (not it["pseudo"]) and it["level"] == 5)
    first = placement.finish_session(conn, sid, now=NOW)
    assert first["status"] == "finished"
    vid = next(iter(known_vocab_ids(conn)))
    later = NOW + timedelta(days=5)
    st = review_item(conn, "vocab", vid, "recognition", rating=3, now=later)
    replay = placement.finish_session(conn, sid, now=later)
    assert replay["status"] == "finished" and replay["per_level"] == {}
    row = conn.execute(
        "SELECT stability FROM knowledge_state WHERE item_id=?", (vid,)).fetchone()
    assert abs(row["stability"] - st["stability"]) < 1e-9  # progress preserved


def test_answer_rejects_bad_index_and_closed_session(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for bad in (-1, len(items)):
        try:
            placement.answer(conn, sid, bad, False)
            assert False, "expected IndexError"
        except IndexError:
            pass
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, False)
    placement.finish_session(conn, sid, now=NOW)
    try:
        placement.answer(conn, sid, 0, False)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_bulk_seeding_avoids_per_card_sleep(tmp_path):
    import time
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn, per_level=300)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, not it["pseudo"])
    t0 = time.monotonic()
    result = placement.finish_session(conn, sid, now=NOW)
    elapsed = time.monotonic() - t0
    assert result["status"] == "finished"
    # 1,500 seeded cards; the fsrs Card() default path sleeps 1ms per card,
    # which would take >= 1.5s here and freeze the single-threaded API.
    assert elapsed < 0.75, f"bulk seeding took {elapsed:.2f}s"


def test_filters_ambiguous_and_affix_items(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('a','same','a',5)")
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('b','same','b',5)")
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('～冊','～さつ','counter',5)")
    conn.commit()
    _, items = placement.start_session(conn, per_level=14, seed=42)
    readings = {it["reading"] for it in items}
    assert "same" not in readings and "～さつ" not in readings


def test_adaptive_tie_breaker_and_resume(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn, per_level=20)
    sid, items = placement.start_session(conn, per_level=14, seed=42)
    resumed_sid, _, resumed = placement.start_or_resume(conn)
    assert resumed and resumed_sid == sid
    n3_hits = 0
    state = placement.session_state(items)
    while not state["done"] and items[state["item"]["index"]]["phase"] == "base":
        index = state["item"]["index"]
        item = items[index]
        known = item["level"] == 3 and n3_hits < 11
        if known:
            n3_hits += 1
        state = respond(conn, sid, item, index, known)
    assert not state["done"]
    tie_breaker = items[state["item"]["index"]]
    assert tie_breaker["level"] == 3 and tie_breaker["phase"] == "reserve"
    state = respond(conn, sid, tie_breaker, state["item"]["index"], True)
    assert state["done"] and state["answered"] == 71
