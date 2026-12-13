"""Scenario and deck lessons share vocabulary IDs and the normal review queue."""
import re
from collections import Counter

from fsrs import Card
from app.engine.fsrs_scheduler import save_card
from app.engine.lesson_content import LESSONS

WORDS_PER_LESSON = 3
SCENARIO_TERMS = {(w["expression"], w["reading"])
                  for lesson in LESSONS.values() for w in lesson["words"]}
_COLORS = (("青", "あお", "blue"), ("赤", "あか", "red"), ("白", "しろ", "white"),
           ("黄色", "きいろ", "yellow"), ("茶色", "ちゃいろ", "brown"))


def study_meaning(row):
    # The example in this source gloss contains the answer (はん).
    if (row['expression'], row['reading'], row['meaning']) == (
            '半', 'はん', 'half (e.g., にじはん | half-past two)'):
        return 'half (as in half-past two)'
    # Distinguish “blue” the color from “blue” describing a thing. Keep the
    # imported deck, placement choices and learner-edited glosses unchanged.
    for noun, reading, gloss in _COLORS:
        if row["meaning"] != gloss:
            continue
        form = (row["expression"], row["reading"])
        if form == (noun, reading):
            return f"{gloss} (noun)"
        if form == (noun + "い", reading + "い"):
            return f"{gloss} (i-adjective)"
    return row["meaning"]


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


def _deck_words(conn, level):
    # Isolated audio needs one pronounceable reading, not a suffix, alternative
    # list or usage note. Reserve authored words for their contextual lessons.
    # Production reviews mix levels. Hold back identical English cues until
    # there's context for distinguishing their answers, even across levels.
    cue_counts = Counter(study_meaning(row).strip().casefold() for row in conn.execute(
        "SELECT expression, reading, meaning FROM vocab_items"))
    rows = conn.execute("""
        SELECT v.id, v.expression, v.reading, v.meaning, k.id AS recall_card
        FROM vocab_items v LEFT JOIN knowledge_state k
          ON k.item_type='vocab' AND k.item_id=CAST(v.id AS TEXT) AND k.direction='production'
        WHERE v.supplemental=0 AND v.jlpt_level=? AND v.meaning<>''
          AND v.meaning NOT LIKE '%prefix%' AND v.meaning NOT LIKE '%suffix%'
          AND v.reading<>'' AND v.reading NOT GLOB '*[^ぁ-ゖァ-ヺー]*'
          AND v.expression<>'' AND v.expression NOT GLOB '*[;～〜]*'
        ORDER BY v.id
    """, (level,))
    for row in rows:
        if (row["expression"], row["reading"]) in SCENARIO_TERMS:
            continue
        # Some imported noun entries give the verb's audio (運動 vs うんどうする).
        # Don't present that pair in isolation, or trim real verb endings like 刷る.
        if row['reading'].endswith('する') and re.fullmatch(r'[一-龯々]+', row['expression']):
            continue
        meaning = study_meaning(row)
        if all(re.fullmatch(r'-\w+|\w+-', sense.strip()) for sense in re.split('[,;]', meaning)):
            continue  # only affix senses, e.g. "super-, ultra-, hyper-"
        if row['expression'] in meaning or row['reading'] in meaning:
            continue
        if meaning.strip() and cue_counts[meaning.strip().casefold()] == 1:
            yield {**row, "meaning": meaning}


def plan_deck(conn, level):
    words = []
    remaining = 0
    for row in _deck_words(conn, level):
        if row["recall_card"] is not None:
            continue
        remaining += 1
        if len(words) < WORDS_PER_LESSON:
            words.append({key: row[key] for key in ("id", "expression", "reading", "meaning")})
    return {"words": words, "remaining": remaining}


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
    lesson_words(conn, lesson, ids)  # Validate all targets before writing any cards.
    _schedule_missing(conn, ids)


def complete_deck(conn, level, ids):
    # A retry may arrive after the queue has moved on to the next batch.
    eligible = {row["id"] for row in _deck_words(conn, level)}
    if (not 1 <= len(ids) <= WORDS_PER_LESSON or len(set(ids)) != len(ids)
            or not eligible.issuperset(ids)):
        raise ValueError("Choose distinct words from this deck level")
    _schedule_missing(conn, ids)


def _schedule_missing(conn, ids):
    with conn:
        for word_id in ids:
            existing = _directions(conn, word_id)
            for direction in ("recognition", "production"):
                if direction not in existing:
                    save_card(conn, "vocab", str(word_id), direction, Card(), commit=False)
