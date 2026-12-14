import json
from datetime import UTC, datetime, timedelta

import pytest

from app.db import connect, init_db
from app.engine import placement
from app.engine.fsrs_scheduler import review_item
from app.engine.known_set import known_vocab_ids

NOW = datetime(2026, 7, 21, 12, 0, tzinfo=UTC)


def seed_vocab(conn, per_level=10):
    i = 0
    for level in (5, 4, 3, 2, 1):
        for _ in range(per_level):
            i += 1
            conn.execute(
                "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,?)",
                (f"w{i}", chr(ord('あ') + i // 40) + chr(ord('あ') + i % 40), f"m{i}", level))
    conn.commit()


def respond(conn, sid, item, index, known):
    choice = item["correct_choice"] if known and not item["pseudo"] else (0 if known else None)
    return placement.answer(conn, sid, index, known, choice)


def test_start_builds_sampled_session(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    _, items = placement.start_session(conn, per_level=5, seed=42)
    real = [it for it in items if not it["pseudo"]]
    pseudo = [it for it in items if it["pseudo"]]
    assert len(real) == 25 and len(pseudo) == 10
    assert all("reading" in it and "choices" in it for it in items)


def test_choices_do_not_repeat_a_shared_meaning_or_offer_the_answer_twice():
    conn = connect(':memory:'); init_db(conn)
    seed_vocab(conn)
    conn.execute("UPDATE vocab_items SET meaning='shared' WHERE id IN (1,2,3)")
    meanings = dict(conn.execute('SELECT id, meaning FROM vocab_items'))
    _, items = placement.start_session(conn, per_level=10, seed=42)
    for item in items:
        assert len(set(item['choices'])) == 4
        if not item['pseudo']:
            assert item['choices'][item['correct_choice']] == meanings[item['vocab_id']]
    conn.close()


@pytest.mark.parametrize("hits, estimate", [(9, 0.15), (10, 0.167), (50, 0.833), (51, 0.85)])
def test_only_confirmed_words_seed_recognition_across_sampling_cutoffs(hits, estimate):
    conn = connect(":memory:"); init_db(conn)
    seed_vocab(conn, per_level=65)
    sid, items = placement.start_session(conn, per_level=60, seed=12)
    if hits >= 50:
        answers = [False] * 9 + [True] * 50 + [hits == 51]
    else:
        answers = [True] * 9 + [False] * 50 + [hits == 10]
    confirmed = set()
    state = placement.session_state(items)
    while not state["done"]:
        index = state["item"]["index"]
        item = items[index]
        correct = item["level"] == 3 and answers.pop(0)
        if correct:
            confirmed.add(str(item["vocab_id"]))
        state = respond(conn, sid, item, index, correct)
    result = placement.finish_session(conn, sid, now=NOW)
    assert result["status"] == "finished"
    assert not answers and len(confirmed) == hits
    assert result["per_level"][3]["ratio"] == estimate
    assert known_vocab_ids(conn) == confirmed


def test_result_separates_verified_words_from_the_adjusted_estimate():
    conn = connect(":memory:"); init_db(conn)
    seed_vocab(conn, per_level=14)
    sid, items = placement.start_session(conn, per_level=14, seed=42)
    base = [it for it in items if it["level"] == 5 and it["phase"] == "base"]
    correct = {it["vocab_id"] for it in base[:6]}
    wrong = base[6]
    false_alarm = next(it for it in items if it["pseudo"])
    state = placement.session_state(items)
    while not state["done"]:
        index = state["item"]["index"]
        item = items[index]
        if item is wrong:
            state = placement.answer(conn, sid, index, True, (item["correct_choice"] + 1) % 4)
        else:
            known = item["vocab_id"] in correct or item is false_alarm
            state = respond(conn, sid, item, index, known)

    resumed_sid, saved, resumed = placement.start_or_resume(conn)
    assert resumed and resumed_sid == sid
    misses = {it["vocab_id"] for it in saved if it["level"] == 5 and it["answer"] is False}
    assert misses == {it["vocab_id"] for it in base[6:]}
    result = placement.finish_session(conn, sid, now=NOW)
    assert result["false_alarm_rate"] == 0.1
    info = result["per_level"][5]
    assert info["raw_ratio"] == 0.5 and info["ratio"] == 0.4
    assert info["verified_count"] == 6 and info["tested_count"] == 12
    assert known_vocab_ids(conn) == {str(vid) for vid in correct}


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
    assert abs(row["stability"] - st["stability"]) < 1e-9


def test_retake_preserves_review_progress_and_only_adds_new_recognition():
    conn = connect(":memory:"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=3, seed=42)
    lapsed, retained, new = [it["vocab_id"] for it in items if it["level"] == 5]
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, it["vocab_id"] in (lapsed, retained))
    placement.finish_session(conn, sid, now=NOW)
    later = NOW + timedelta(days=5)
    review_item(conn, "vocab", str(lapsed), "recognition", rating=1, now=later)
    review_item(conn, "vocab", str(new), "production", rating=3, now=later)
    assert known_vocab_ids(conn) == {str(retained)}

    def schedules():
        return {(row['item_id'], row['direction']): tuple(row) for row in conn.execute(
            'SELECT item_id, direction, card_json, due, state, stability FROM knowledge_state')}

    before = schedules()
    sid, items = placement.start_session(conn, per_level=3, seed=42)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, it["vocab_id"] in (lapsed, new))
    placement.finish_session(conn, sid, now=later)
    assert known_vocab_ids(conn) == {str(retained), str(new)}
    after = schedules()
    assert after.keys() - before.keys() == {(str(new), 'recognition')}
    assert before.items() <= after.items()


def test_answer_rejects_bad_index_and_closed_session(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for bad in (-1, 1, len(items)):
        with pytest.raises(IndexError, match="not the current item"):
            placement.answer(conn, sid, bad, False)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, False)
    placement.finish_session(conn, sid, now=NOW)
    with pytest.raises(ValueError, match="not open"):
        placement.answer(conn, sid, 0, False)


def test_perfect_sample_does_not_seed_the_rest_of_a_large_deck():
    conn = connect(":memory:"); init_db(conn)
    seed_vocab(conn, per_level=300)
    sid, items = placement.start_session(conn, per_level=5, seed=42)
    for idx, it in enumerate(items):
        respond(conn, sid, it, idx, not it["pseudo"])
    result = placement.finish_session(conn, sid, now=NOW)
    assert all(info["ratio"] == 1.0 for info in result["per_level"].values())
    assert known_vocab_ids(conn) == {str(it["vocab_id"]) for it in items if not it["pseudo"]}


def test_filters_ambiguous_and_affix_items(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_vocab(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('花','はな','flower',5)")
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('鼻','はな','nose',5)")
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES ('～冊','～さつ','counter',5)")
    conn.commit()
    _, items = placement.start_session(conn, per_level=14, seed=42)
    readings = {it["reading"] for it in items}
    assert "はな" not in readings and "～さつ" not in readings


def test_only_kana_readings_are_eligible_even_on_resume():
    conn = connect(":memory:"); init_db(conn)
    conn.executemany("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,4)",
                     [("いただく", "頂く", "receive"), ("無", "", "none"), ("コーヒー", "コーヒー", "coffee")])
    sid, items = placement.start_session(conn, seed=2)
    assert [it['reading'] for it in items if not it['pseudo']] == ['コーヒー']
    items.insert(0, {**next(it for it in items if not it['pseudo']), 'reading': '頂く', 'vocab_id': 1})
    conn.execute('UPDATE placement_sessions SET payload_json=? WHERE id=?', (json.dumps(items), sid))
    _, saved, resumed = placement.start_or_resume(conn)
    first = placement.session_state(saved)['item']
    assert resumed and first['reading'] != '頂く'
    assert placement.answer(conn, sid, first['index'], False)['answered'] == 1


def test_placement_choices_do_not_require_kanji_when_resuming():
    conn = connect(':memory:'); init_db(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                 " VALUES ('参る','まいる','humble expression for 行く and 来る',4)")
    sid, items = placement.start_session(conn, seed=2)
    real = next(item for item in items if not item['pseudo'])
    items = [real]
    real['choices'] = ['humble expression for 行く and 来る', 'humble form of 言う (いう)', 'to stay', 'to work']
    real['correct_choice'] = 0
    conn.execute('UPDATE placement_sessions SET payload_json=? WHERE id=?', (json.dumps(items), sid))
    _, saved, resumed = placement.start_or_resume(conn)
    item = placement.session_state(saved)['item']
    assert resumed and item['choices'][0] == 'humble expression for いく and くる'
    assert item['choices'][1] == 'humble form of いう'
    placement.answer(conn, sid, item['index'], True, 0)
    placement.finish_session(conn, sid)
    assert known_vocab_ids(conn) == {str(real['vocab_id'])}
    conn.close()


def test_supplemental_lesson_words_are_not_jlpt_prompts_or_choices():
    conn = connect(":memory:"); init_db(conn)
    seed_vocab(conn, per_level=4)
    conn.execute(
        "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level,supplemental)"
        " VALUES ('レシート','れしーと','receipt',5,1)")
    _, items = placement.start_session(conn, per_level=5, seed=42)
    assert all(it["reading"] != "れしーと" and "receipt" not in it["choices"] for it in items)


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
