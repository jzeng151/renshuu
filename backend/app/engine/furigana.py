from app.engine.known_set import KNOWN_STABILITY_DAYS
from app.engine.morphology import katakana_to_hiragana, reading_tokens


def _is_kanji(ch):
    return "一" <= ch <= "鿿" or ch == "々"


def known_kanji_set(conn):
    rows = conn.execute(
        "SELECT item_id FROM knowledge_state WHERE item_type='kanji'"
        " AND direction='recognition' AND state='Review' AND stability >= ?",
        (KNOWN_STABILITY_DAYS,))
    return {r["item_id"] for r in rows}


def annotate(text, known, mode="unknown", readings=None):
    out = []
    for t in reading_tokens(text, readings):
        kanji = [c for c in t["surface"] if _is_kanji(c)]
        needs = (bool(kanji) and mode != "off"
                 and (mode == "all" or any(c not in known for c in kanji)))
        ruby = katakana_to_hiragana(t["kana"]) if needs and t["kana"] else None
        out.append({"surface": t["surface"], "ruby": ruby})
    return out
