"""Scenario vocabulary shares the normal vocabulary cache and review queue."""
from fsrs import Card
from app.engine.fsrs_scheduler import save_card

WORDS_PER_LESSON = 3


def seed_words(conn, lessons):
    # Reuse imported IDs (including homographs with different readings) so a
    # lesson never forks the learner's review history for an existing word.
    with conn:
        # Keep lesson and recall meanings consistent. Match only original
        # source glosses so custom notes and other readings are not replaced.
        conn.executemany(
            "UPDATE vocab_items SET meaning=? WHERE expression=? AND reading=? AND meaning=?",
            [("over there; that way (polite)", "あちら", "あちら", "this way (polite)"),
             ("ticket gate; ticket inspection", "改札", "かいさつ", "examination of tickets"),
             ("meeting up; appointment", "待ち合わせ", "まちあわせ", "appointment")])
        conn.executemany(
            "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level,supplemental)"
            " VALUES (:expression,:reading,:meaning,:level,1)"
            " ON CONFLICT(expression,reading) DO NOTHING",
            (word for lesson in lessons for word in lesson["words"]))


def _words(conn, lesson):
    for word in lesson["words"]:
        row = conn.execute("SELECT id FROM vocab_items WHERE expression=? AND reading=?",
                           (word["expression"], word["reading"])).fetchone()
        if row:
            yield {**word, "id": row["id"]}


def _directions(conn, word_id):
    return {row["direction"] for row in conn.execute(
        "SELECT direction FROM knowledge_state WHERE item_type='vocab' AND item_id=?",
        (str(word_id),))}


def plan_lesson(conn, lesson):
    # A placement hit can already have a recognition card but no recall card.
    new = [word for word in _words(conn, lesson) if len(_directions(conn, word["id"])) < 2]
    return {**lesson, "words": new[:WORDS_PER_LESSON]}


def practice_targets(conn, lesson, new_words):
    # Fill an incomplete batch with upcoming recall cards from the same scene.
    targets = [{k: w[k] for k in ("id", "expression", "reading")} for w in new_words]
    remaining = WORDS_PER_LESSON - len(targets)
    if not remaining:
        return targets
    selected = {w["id"] for w in new_words}
    ids = [str(w["id"]) for w in _words(conn, lesson) if w["id"] not in selected]
    if not ids:
        return targets
    marks = ",".join("?" for _ in ids)
    targets.extend(dict(row) for row in conn.execute(
        "SELECT v.id, v.expression, v.reading FROM knowledge_state k"
        " JOIN vocab_items v ON v.id=CAST(k.item_id AS INTEGER)"
        " WHERE k.item_type='vocab' AND k.direction='production'"
        " AND EXISTS (SELECT 1 FROM knowledge_state r WHERE r.item_type='vocab'"
        " AND r.item_id=k.item_id AND r.direction='recognition')"
        f" AND k.item_id IN ({marks}) ORDER BY k.due,k.id LIMIT ?",
        (*ids, remaining)))
    return targets


def lesson_words(conn, lesson, ids):
    # Replays must resolve the original selection, not the next unseen batch.
    words = {word["id"]: word for word in _words(conn, lesson)}
    if (not 1 <= len(ids) <= WORDS_PER_LESSON or len(set(ids)) != len(ids)
            or any(i not in words for i in ids)):
        raise ValueError("Choose distinct words from this scenario")
    return [words[i] for i in ids]


def complete_lesson(conn, lesson, ids):
    words = lesson_words(conn, lesson, ids)
    with conn:
        for word in words:
            word_id = word["id"]
            existing = _directions(conn, word_id)
            for direction in ("recognition", "production"):
                if direction not in existing:
                    save_card(conn, "vocab", str(word_id), direction, Card(), commit=False)
