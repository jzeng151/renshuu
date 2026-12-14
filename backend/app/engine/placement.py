import json
import random
import re
from datetime import UTC, datetime, timedelta

from fsrs import Card, State

from app.engine.fsrs_scheduler import save_card
from app.engine.morphology import analyze, katakana_to_hiragana

PSEUDOWORDS = ["へまくり", "ずいばんこ", "こておち", "ちゃむける", "りんそだつ",
               "みぞくれ", "はんてま", "ぐらしき", "のびさく", "たれぼしい",
               "うちなべる", "けもさる"]
BASE_PER_LEVEL = 12
MAX_PER_LEVEL = 60
PSEUDO_COUNT = 10
MAX_PSEUDO_CLAIMS = 2
HIGH_RATIO = 0.85
LOW_RATIO = 0.15
SEED_STABILITY_DAYS = 30.0
KANA = re.compile(r"[ぁ-ゖァ-ヺー]+")
JAPANESE = re.compile(r"([ぁ-ゖァ-ヺー々一-鿿]+)(?:\s*\(([ぁ-ゖァ-ヺー]+)\))?")
KANJI = re.compile(r"[一-鿿々]")


def _eligible_rows(conn, level):
    rows = conn.execute(
        "SELECT id, reading, meaning FROM vocab_items v"
        " WHERE jlpt_level=? AND supplemental=0"
        " AND expression NOT GLOB '*[;～〜]*'"
        " AND (SELECT COUNT(*) FROM vocab_items h WHERE h.reading=v.reading)=1",
        (level,))
    return [r for r in rows if KANA.fullmatch(r["reading"])]


def _choices(meanings, correct_index, rng):
    available = len(meanings) - 1
    indices = rng.sample(range(available), min(3, available))
    picked = [meanings[i if i < correct_index else i + 1] for i in indices]
    while len(picked) < 3:
        picked.append("None of these")
    correct = meanings[correct_index]
    choices = picked + [correct]
    rng.shuffle(choices)
    return choices, choices.index(correct)


def start_session(conn, per_level=MAX_PER_LEVEL, seed=None):
    rng = random.Random(seed)
    per_level = min(per_level, MAX_PER_LEVEL)
    items = []
    all_meanings = {}
    for level in (5, 4, 3, 2, 1):
        rows = _eligible_rows(conn, level)
        meanings = list(dict.fromkeys(row["meaning"] for row in rows))
        indices = {meaning: i for i, meaning in enumerate(meanings)}
        all_meanings.update(indices)
        for position, row in enumerate(rng.sample(rows, min(per_level, len(rows)))):
            choices, correct_choice = _choices(meanings, indices[row["meaning"]], rng)
            items.append({"vocab_id": row["id"], "reading": row["reading"],
                          "level": level, "pseudo": False, "answer": None,
                          "claimed": None, "choices": choices,
                          "correct_choice": correct_choice,
                          "phase": "base" if position < min(BASE_PER_LEVEL, per_level) else "reserve"})
    pool = list(all_meanings)
    pool.extend(f"No matching meaning {n}" for n in range(1, 5 - len(pool)))
    for word in rng.sample(PSEUDOWORDS, min(PSEUDO_COUNT, len(PSEUDOWORDS))):
        items.append({"vocab_id": None, "reading": word, "level": None,
                      "pseudo": True, "answer": None, "claimed": None,
                      "choices": rng.sample(pool, 4),
                      "correct_choice": None, "phase": "base"})
    rng.shuffle(items)
    cur = conn.execute(
        "INSERT INTO placement_sessions(created_at,status,payload_json) VALUES (?,?,?)",
        (datetime.now(UTC).isoformat(), "open", json.dumps(items, ensure_ascii=False)))
    conn.commit()
    return cur.lastrowid, items


def start_or_resume(conn, per_level=MAX_PER_LEVEL):
    for row in conn.execute(
            "SELECT id,payload_json FROM placement_sessions WHERE status='open' ORDER BY id DESC"):
        items = json.loads(row["payload_json"])
        if items and "choices" in items[0]:
            return row["id"], items, True
    sid, items = start_session(conn, per_level=per_level)
    return sid, items, False


def _load(conn, sid):
    row = conn.execute("SELECT * FROM placement_sessions WHERE id=?", (sid,)).fetchone()
    if row is None:
        raise KeyError(f"no placement session {sid}")
    return row, json.loads(row["payload_json"])


def _false_alarm_rate(items):
    pseudos = [it for it in items if it["pseudo"] and it["answer"] is not None]
    return sum(bool(it["claimed"]) for it in pseudos) / len(pseudos) if pseudos else 0.0


def _score(items, level, extra_hits=0, extra_answers=0):
    answered = [it for it in items if it["level"] == level and it["answer"] is not None]
    hits = sum(bool(it["answer"]) for it in answered) + extra_hits
    raw = hits / (len(answered) + extra_answers) if answered or extra_answers else 0.0
    return max(0.0, raw - _false_alarm_rate(items))


def _band(score):
    if score >= HIGH_RATIO:
        return "high"
    if score <= LOW_RATIO:
        return "low"
    return "middle"


def _next_index(items):
    for index, item in enumerate(items):
        if item["phase"] == "base" and item["answer"] is None and KANA.fullmatch(item["reading"]):
            return index
    for level in (5, 4, 3, 2, 1):
        reserve = [(i, it) for i, it in enumerate(items)
                   if it["level"] == level and it["phase"] == "reserve" and it["answer"] is None
                   and KANA.fullmatch(it["reading"])]
        if not reserve:
            continue
        remaining = len(reserve)
        if _band(_score(items, level, 0, remaining)) != _band(_score(items, level, remaining, remaining)):
            return reserve[0][0]
    return None


def _spoken_choice(meaning):
    if not KANJI.search(meaning):
        return meaning

    def reading(match):
        word, supplied = match.groups()
        if not KANJI.search(word):
            return match.group()
        if supplied:
            return supplied
        return ''.join(katakana_to_hiragana(t['kana']) if KANJI.search(t['surface']) else t['surface']
                       for t in analyze(word))

    return JAPANESE.sub(reading, meaning)


def session_state(items):
    index = _next_index(items)
    answered = sum(it["answer"] is not None for it in items)
    if index is None:
        return {"done": True, "answered": answered, "max_items": len(items)}
    item = items[index]
    return {"done": False, "answered": answered, "max_items": len(items),
            "item": {"index": index, "reading": item["reading"],
                     "choices": [_spoken_choice(choice) for choice in item["choices"]]}}


def answer(conn, sid, index, known, choice=None):
    row, items = _load(conn, sid)
    if row["status"] != "open":
        raise ValueError(f"placement session {sid} is {row['status']}, not open")
    if not (0 <= index < len(items)) or index != _next_index(items):
        raise IndexError(f"index {index} is not the current item for session {sid}")
    item = items[index]
    if known and (choice is None or not 0 <= choice < len(item["choices"])):
        raise ValueError("a valid meaning choice is required when claiming a word")
    item["claimed"] = bool(known)
    item["answer"] = bool(known and not item["pseudo"] and choice == item["correct_choice"])
    conn.execute("UPDATE placement_sessions SET payload_json=? WHERE id=?",
                 (json.dumps(items, ensure_ascii=False), sid))
    conn.commit()
    return session_state(items)


def _seeded_card(now, card_id):
    card = Card(card_id=card_id)
    card.state = State.Review
    card.stability = SEED_STABILITY_DAYS
    card.difficulty = 5.0
    card.due = now + timedelta(days=int(SEED_STABILITY_DAYS))
    card.last_review = now
    return card


def finish_session(conn, sid, now=None):
    now = now or datetime.now(UTC)
    row, items = _load(conn, sid)
    if row["status"] != "open":
        return {"status": row["status"], "per_level": {}, "pseudo_claims": 0}
    if _next_index(items) is not None:
        raise ValueError("placement session is not complete")
    pseudo_claims = sum(bool(it["claimed"]) for it in items if it["pseudo"])
    if pseudo_claims > MAX_PSEUDO_CLAIMS:
        conn.execute("UPDATE placement_sessions SET status='inflated' WHERE id=?", (sid,))
        conn.commit()
        return {"status": "inflated", "per_level": {},
                "pseudo_claims": pseudo_claims,
                "false_alarm_rate": round(_false_alarm_rate(items), 3)}
    false_alarm_rate = _false_alarm_rate(items)
    per_level = {}
    for level in (5, 4, 3, 2, 1):
        answered = [it for it in items if it["level"] == level and it["answer"] is not None]
        verified = [it["vocab_id"] for it in answered if it["answer"]]
        ratio = _score(items, level)
        per_level[level] = {"ratio": round(ratio, 3),
                            "raw_ratio": round(len(verified) / len(answered), 3) if answered else 0.0,
                            "verified_count": len(verified),
                            "tested_count": len(answered),
                            "claimed": verified}
        for vid in verified:
            if conn.execute("SELECT 1 FROM knowledge_state WHERE item_type='vocab'"
                            " AND item_id=? AND direction='recognition'", (str(vid),)).fetchone():
                continue
            save_card(conn, "vocab", str(vid), "recognition", _seeded_card(now, vid), commit=False)
    conn.execute("UPDATE placement_sessions SET status='finished' WHERE id=?", (sid,))
    conn.commit()
    return {"status": "finished", "per_level": per_level,
            "pseudo_claims": pseudo_claims,
            "false_alarm_rate": round(false_alarm_rate, 3)}
