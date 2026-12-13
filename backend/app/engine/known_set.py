KNOWN_STABILITY_DAYS = 14.0

_RECOGNIZED = """
    k.item_type='vocab' AND k.direction='recognition'
    AND k.state='Review' AND k.stability >= ?
"""
_KNOWN_WORDS = f"""
    FROM knowledge_state k JOIN vocab_items v
      ON v.id = CAST(k.item_id AS INTEGER) AND CAST(v.id AS TEXT) = k.item_id
    WHERE {_RECOGNIZED}
"""


def known_vocab_ids(conn):
    rows = conn.execute(f"SELECT item_id FROM knowledge_state k WHERE {_RECOGNIZED}",
                        (KNOWN_STABILITY_DAYS,))
    return {row[0] for row in rows}


def known_vocab_count(conn):
    return conn.execute(f"SELECT COUNT(*) FROM knowledge_state k WHERE {_RECOGNIZED}",
                        (KNOWN_STABILITY_DAYS,)).fetchone()[0]


def known_words(conn):
    return conn.execute(f"SELECT v.expression, v.reading {_KNOWN_WORDS}", (KNOWN_STABILITY_DAYS,))


def words_for_kanji(conn, kanji):
    return conn.execute(f"""
        SELECT v.expression, v.reading, v.meaning {_KNOWN_WORDS}
        AND instr(v.expression, ?) > 0 ORDER BY v.id LIMIT 10
    """, (KNOWN_STABILITY_DAYS, kanji))
