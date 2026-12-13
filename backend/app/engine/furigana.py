from app.engine.known_set import KNOWN_STABILITY_DAYS
from app.engine.morphology import reading_tokens


# CJK unified ideographs + iteration mark; enough for JLPT-band vocabulary.
def _is_kanji(ch):
    return "一" <= ch <= "鿿" or ch == "々"


def _kata_to_hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def known_kanji_set(conn):
    rows = conn.execute(
        "SELECT item_id FROM knowledge_state WHERE item_type='kanji'"
        " AND direction='recognition' AND state='Review' AND stability >= ?",
        (KNOWN_STABILITY_DAYS,))
    return {r["item_id"] for r in rows}


def annotate(text, known, mode="unknown", readings=None):
    # Spec section 4: ruby over the WHOLE word if any kanji in it is unknown.
    out = []
    for t in reading_tokens(text, readings):
        kanji = [c for c in t["surface"] if _is_kanji(c)]
        needs = (bool(kanji) and mode != "off"
                 and (mode == "all" or any(c not in known for c in kanji)))
        ruby = _kata_to_hira(t["kana"]) if needs and t["kana"] else None
        out.append({"surface": t["surface"], "ruby": ruby})
    return out
