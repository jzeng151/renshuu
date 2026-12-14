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
_STUDY_GLOSSES = {
    ('半', 'はん', 'half (e.g., にじはん | half-past two)'): 'half (as in half-past two)',
    **{(noun, kana, gloss): f'{gloss} (noun)' for noun, kana, gloss in _COLORS},
    **{(noun + 'い', kana + 'い', gloss): f'{gloss} (i-adjective)' for noun, kana, gloss in _COLORS},
}


def study_meaning(row):
    key = row['expression'], row['reading'], row['meaning']
    return _STUDY_GLOSSES.get(key, row['meaning'])


def seed_words(conn, lessons):
    with conn:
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
    words = {str(word["id"]): word for word in _words(conn, lesson)}
    marks = ",".join("?" for _ in words)
    completed = conn.execute(f"""
        SELECT p.item_id FROM knowledge_state p
        JOIN knowledge_state r ON r.item_type=p.item_type AND r.item_id=p.item_id
        WHERE p.item_type='vocab' AND p.direction='production' AND r.direction='recognition'
          AND p.item_id IN ({marks}) ORDER BY p.due, p.id
    """, tuple(words))
    studied = [words.pop(row[0]) for row in completed]
    new = list(words.values())[:WORDS_PER_LESSON]
    previous = [_target(word) for word in studied[:WORDS_PER_LESSON]]
    plan = {**lesson, "words": new}
    if new:
        plan["previous"] = previous
    targets = [_target(word) for word in new] + previous
    return plan, targets[:WORDS_PER_LESSON]


def _target(word):
    return {key: word[key] for key in ("id", "expression", "reading")}


def _cue_counts(conn):
    meanings = conn.execute('SELECT meaning FROM vocab_items')
    counts = Counter(meaning.strip().casefold() for meaning, in meanings)
    expressions = tuple(word for word, _, _ in _STUDY_GLOSSES)
    marks = ','.join('?' for _ in expressions)
    for row in conn.execute(
        f'SELECT expression, reading, meaning FROM vocab_items WHERE expression IN ({marks})', expressions
    ):
        cue = study_meaning(row)
        if cue != row['meaning']:
            counts[row['meaning'].strip().casefold()] -= 1
            counts[cue.strip().casefold()] += 1
    return counts


def _deck_words(conn, level):
    cue_counts = _cue_counts(conn)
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
        if row['reading'].endswith('する') and re.fullmatch(r'[一-龯々]+', row['expression']):
            continue
        meaning = study_meaning(row)
        if '-' in meaning and all(re.fullmatch(r'-\w+|\w+-', sense.strip()) for sense in re.split('[,;]', meaning)):
            continue
        if row['expression'] in meaning or row['reading'] in meaning:
            continue
        cue = meaning.strip().casefold()
        if cue and cue_counts[cue] == 1:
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


def lesson_words(conn, lesson, ids):
    words = {word["id"]: word for word in _words(conn, lesson)}
    if (not 1 <= len(ids) <= WORDS_PER_LESSON or len(set(ids)) != len(ids)
            or any(i not in words for i in ids)):
        raise ValueError("Choose distinct words from this scenario")
    return [words[i] for i in ids]


def complete_lesson(conn, lesson, ids):
    lesson_words(conn, lesson, ids)
    _schedule_missing(conn, ids)


def complete_deck(conn, level, ids):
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
