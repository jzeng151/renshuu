from functools import lru_cache

from app.engine.known_set import known_words
from app.engine.morphology import analyze, content_lemmas, is_content

INPUT_MIN = 0.98
CONVERSATION_MIN = 0.95


@lru_cache(maxsize=16384)
def _vocab_lemmas(expression, reading):
    lemmas = content_lemmas(expression)
    if reading != expression:
        lemmas.update(content_lemmas(reading))
    return frozenset(lemmas)


def known_lemma_set(conn):
    lemmas = set()
    for expression, reading in known_words(conn):
        lemmas.update(_vocab_lemmas(expression, reading))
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
