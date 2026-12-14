import logging
import random

from app.engine.conversation import THINK_RE
from app.engine.coverage import INPUT_MIN, check_coverage, known_lemma_set
from app.engine.morphology import content_lemmas

MAX_RETRIES = 2

PROMPT = """あなたは日本語の先生です。学習者のための短い読み物を書いてください。
ルール:
- 3文から5文だけ。とても簡単な言葉だけを使う。
- できれば次のリストの言葉を使う: {words}
- 読み物の本文だけを書いてください。タイトルや説明は書かない。
"""

SIMPLIFY = ("次の文章を、もっと簡単な言葉だけで書き直してください。"
            "意味はだいたい同じままで、3文から5文で。本文だけを書いてください。\n\n{text}")


async def generate_passage(conn, llm, sample_size=40, min_known=50, seed=None,
                           *, targets=(), topic=""):
    known = known_lemma_set(conn)
    if len(known) < min_known:
        return {"text": None, "passes": False, "ratio": 0.0,
                "reason": "known set too small; do placement first"}
    words = random.Random(seed).sample(sorted(known), min(sample_size, len(known)))
    focus = ""
    allowed_new = set()
    if targets:
        focus = f"\n場面：{topic}。次の表現をすべてそのまま使ってください：{'、'.join(targets)}"
        for target in targets:
            allowed_new.update(content_lemmas(target))
    prompt = PROMPT.format(words="、".join(words))
    for _ in range(MAX_RETRIES + 1):
        text = await llm.chat([{"role": "user", "content": prompt + focus}])
        text = THINK_RE.sub("", text).strip()
        result = check_coverage(text, known, allowed_new, INPUT_MIN)
        if result["passes"] and all(target in text for target in targets):
            break
        prompt = SIMPLIFY.format(text=text)
    else:
        logging.getLogger(__name__).warning(
            'Input retries exhausted: coverage=%.3f missing_targets=%d',
            result['ratio'], sum(target not in text for target in targets))
        if targets:
            return {"text": None, "passes": False, "ratio": result["ratio"],
                    "reason": "no suitable passage for the lesson"}
    return {"text": text, "passes": result["passes"], "ratio": result["ratio"]}
