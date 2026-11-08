import json
from collections import Counter
from app.engine.known_set import known_vocab_ids


def _known_expressions(conn):
    ids = known_vocab_ids(conn)
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT expression FROM vocab_items WHERE CAST(id AS TEXT) IN ({marks})",
        tuple(ids))
    return [r["expression"] for r in rows]


# Coarse FSRS Good-path approximation for the pace preview (spec section 6:
# "projected-review-load preview before any pace change is saved"). Each new
# kanji adds 2 cards (meaning + reading); each card is modeled as reviewing at
# these day offsets. At steady state every offset contributes one cohort/day.
REVIEW_OFFSETS = [0, 1, 3, 7, 14, 30]


def projected_daily_reviews(pace):
    return pace * 2 * len(REVIEW_OFFSETS)


def next_lessons(conn, n=7, commit_taught=False):
    taught_kanji = {r["item_id"] for r in conn.execute(
        "SELECT item_id FROM knowledge_state WHERE item_type='kanji'")}
    taught_comps = {r["component"] for r in conn.execute(
        "SELECT component FROM components WHERE taught=1")}
    known_exprs = _known_expressions(conn)
    # One O(total chars) pass instead of a per-candidate substring scan over
    # every known expression (measured 428ms -> 4ms at 8k known words).
    unlock_counts = Counter()
    for e in known_exprs:
        for ch in set(e):
            unlock_counts[ch] += 1

    candidates = []
    for r in conn.execute("SELECT kanji, strokes, components, topo_order FROM kanji_items"
                          " WHERE topo_order IS NOT NULL AND jlpt_level IS NOT NULL"):
        if r["kanji"] in taught_kanji:
            continue
        candidates.append((-unlock_counts.get(r["kanji"], 0), r["topo_order"],
                           r["strokes"] if r["strokes"] is not None else 99,
                           r["kanji"], json.loads(r["components"])))
    candidates.sort()

    # Dedup is deliberately one-directional: a kanji lesson suppresses a LATER
    # redundant component intro for the same character, but a component intro
    # queued as another kanji's prerequisite does NOT suppress that character's
    # own later kanji lesson (the full lesson adds readings and SRS cards).
    lessons, comps_queued, kanji_queued = [], set(), set()
    for _neg, _topo, _strokes, kanji, comps in candidates[: n * 3]:
        if len(kanji_queued) >= n:
            break
        for comp in comps:
            if (comp not in taught_comps and comp not in comps_queued
                    and comp != kanji and comp not in taught_kanji
                    and comp not in kanji_queued):
                lessons.append({"kind": "component", "target": comp})
                comps_queued.add(comp)
        lessons.append({"kind": "kanji", "target": kanji})
        kanji_queued.add(kanji)

    if commit_taught:
        for l in lessons:
            if l["kind"] == "component":
                conn.execute("UPDATE components SET taught=1 WHERE component=?", (l["target"],))
        conn.commit()
    return lessons
