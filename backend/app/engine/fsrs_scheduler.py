import json
from datetime import datetime, timezone
from fsrs import Scheduler, Card, Rating

_scheduler = Scheduler()
RATINGS = {1: Rating.Again, 2: Rating.Hard, 3: Rating.Good, 4: Rating.Easy}


def _load_card(conn, item_type, item_id, direction):
    row = conn.execute(
        "SELECT card_json FROM knowledge_state WHERE item_type=? AND item_id=? AND direction=?",
        (item_type, item_id, direction)).fetchone()
    if row is None:
        return Card()
    return Card.from_dict(json.loads(row["card_json"]))


def save_card(conn, item_type, item_id, direction, card, commit=True):
    conn.execute(
        "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
        " VALUES (?,?,?,?,?,?,?)"
        " ON CONFLICT(item_type,item_id,direction) DO UPDATE SET"
        " card_json=excluded.card_json, due=excluded.due,"
        " state=excluded.state, stability=excluded.stability",
        (item_type, item_id, direction, json.dumps(card.to_dict()),
         card.due.isoformat(), card.state.name,
         card.stability if card.stability is not None else 0.0))
    if commit:
        conn.commit()


def review_item(conn, item_type, item_id, direction, rating, now=None, request_id=None):
    if request_id:
        row = conn.execute(
            "SELECT item_type,item_id,direction,rating,result_json"
            " FROM review_requests WHERE request_id=?", (request_id,)).fetchone()
        if row:
            if (row["item_type"], row["item_id"], row["direction"], row["rating"]) != (
                    item_type, item_id, direction, rating):
                raise ValueError("request_id was already used for a different answer")
            return json.loads(row["result_json"])
    now = now or datetime.now(timezone.utc)
    card = _load_card(conn, item_type, item_id, direction)
    card, _log = _scheduler.review_card(card, RATINGS[rating], review_datetime=now)
    result = {"state": card.state.name,
              "stability": card.stability if card.stability is not None else 0.0,
              "due": card.due.isoformat()}
    save_card(conn, item_type, item_id, direction, card, commit=False)
    if request_id:
        conn.execute(
            "INSERT INTO review_requests(request_id,item_type,item_id,direction,rating,result_json)"
            " VALUES (?,?,?,?,?,?)",
            (request_id, item_type, item_id, direction, rating, json.dumps(result)))
    conn.commit()
    return result


def due_items(conn, limit=50, now=None, *, recall=()):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    # Session recall comes before the regular backlog, but never pull a card
    # forward from the future. Preserve the indexed order for ordinary reviews.
    priority = ""
    if recall:
        marks = ",".join("?" for _ in recall)
        priority = ("CASE WHEN item_type='vocab' AND direction='production'"
                    f" AND item_id IN ({marks}) THEN 0 ELSE 1 END, ")
    rows = conn.execute(
        "SELECT item_type, item_id, direction, due, state FROM knowledge_state"
        f" WHERE due <= ? ORDER BY {priority}due, id LIMIT ?",
        (now.isoformat(), *map(str, recall), limit)).fetchall()
    return [dict(r) for r in rows]
