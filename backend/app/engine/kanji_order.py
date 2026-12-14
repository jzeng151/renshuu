import json
from collections import Counter
from heapq import nsmallest

from app.engine.known_set import known_words

REVIEW_OFFSETS = [0, 1, 3, 7, 14, 30]


def projected_daily_reviews(pace):
    return pace * 2 * len(REVIEW_OFFSETS)


def next_lessons(conn, n=7):
    taught_kanji = {r["item_id"] for r in conn.execute(
        "SELECT item_id FROM knowledge_state WHERE item_type='kanji'")}
    taught_comps = {r["component"] for r in conn.execute(
        "SELECT component FROM components WHERE taught=1")}
    unlock_counts = Counter(ch for word, _ in known_words(conn) for ch in set(word))

    candidates = []
    for r in conn.execute("SELECT kanji, strokes, components, topo_order FROM kanji_items"
                          " WHERE topo_order IS NOT NULL AND jlpt_level IS NOT NULL"):
        if r["kanji"] in taught_kanji:
            continue
        candidates.append((-unlock_counts.get(r["kanji"], 0), r["topo_order"],
                           r["strokes"] if r["strokes"] is not None else 99,
                           r["kanji"], r["components"]))

    lessons = []
    covered = taught_comps | taught_kanji
    for _, _, _, kanji, components in nsmallest(n, candidates):
        covered.add(kanji)
        for comp in json.loads(components):
            if comp not in covered:
                lessons.append({"kind": "component", "target": comp})
                covered.add(comp)
        lessons.append({"kind": "kanji", "target": kanji})
    return lessons
