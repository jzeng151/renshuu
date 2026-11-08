import random
from app.engine.conversation import THINK_RE
from app.engine.coverage import INPUT_MIN, check_coverage, known_lemma_set

MAX_RETRIES = 2

PROMPT = """あなたは日本語の先生です。学習者のための短い読み物を書いてください。
ルール:
- 3文から5文だけ。とても簡単な言葉だけを使う。
- できれば次のリストの言葉を使う: {words}
- 読み物の本文だけを書いてください。タイトルや説明は書かない。
"""

SIMPLIFY = ("次の文章を、もっと簡単な言葉だけで書き直してください。"
            "意味はだいたい同じままで、3文から5文で。本文だけを書いてください。\n\n{text}")


async def generate_passage(conn, llm, sample_size=40, min_known=50, seed=None):
    # Input block, spec section 5: one passage at >= 98% known-word coverage.
    # Best-effort on gate failure (passes=False lets the UI say so); the
    # conversation-style template fallback has no equivalent for passages.
    known = known_lemma_set(conn)
    if len(known) < min_known:
        return {"text": None, "passes": False, "ratio": 0.0,
                "reason": "known set too small; do placement first"}
    words = random.Random(seed).sample(sorted(known), min(sample_size, len(known)))
    text = await llm.chat([{"role": "user",
                            "content": PROMPT.format(words="、".join(words))}])
    text = THINK_RE.sub("", text).strip()
    result = check_coverage(text, known, set(), INPUT_MIN)
    for _ in range(MAX_RETRIES):
        if result["passes"]:
            break
        text = await llm.chat([{"role": "user",
                                "content": SIMPLIFY.format(text=text)}])
        text = THINK_RE.sub("", text).strip()
        result = check_coverage(text, known, set(), INPUT_MIN)
    return {"text": text, "passes": result["passes"], "ratio": result["ratio"]}
