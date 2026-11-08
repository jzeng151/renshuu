from app.engine.known_set import known_vocab_ids
from app.engine.morphology import analyze, is_content

INPUT_MIN = 0.98
CONVERSATION_MIN = 0.95


def known_lemma_set(conn):
    ids = known_vocab_ids(conn)
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT expression, reading FROM vocab_items WHERE CAST(id AS TEXT) IN ({marks})",
        tuple(ids))
    lemmas = set()
    for r in rows:
        for src in (r["expression"], r["reading"]):
            for t in analyze(src):
                if is_content(t):
                    lemmas.add(t["lemma"])
    return lemmas


def check_coverage(text, known_lemmas, allowed_new, minimum):
    content = [t for t in analyze(text) if is_content(t)]
    if not content:
        return {"ratio": 1.0, "passes": True, "unknown": []}
    unknown = [t["lemma"] for t in content
               if t["lemma"] not in known_lemmas and t["lemma"] not in allowed_new]
    ratio = 1.0 - len(unknown) / len(content)
    return {"ratio": round(ratio, 4), "passes": ratio >= minimum,
            "unknown": sorted(set(unknown))}
