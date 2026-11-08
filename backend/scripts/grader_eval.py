import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db import connect, init_db  # noqa: E402
from app.engine.scenarios import seed_scenarios  # noqa: E402
from app.engine.grader import grade_attempt  # noqa: E402
from app.speech.llm import LLMClient, LLMUnavailable  # noqa: E402

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "grader_eval.jsonl"

# Grade each case against a seeded task whose register matches the case;
# register-planted errors are only detectable in a polite/keigo scene.
TASK_BY_REGISTER = {"casual": 1, "polite": 3, "keigo": 5}


async def main():
    # Offline batch: the app's 30s box doesn't apply, and qwen3:32b spills to
    # CPU on a 24GB card, so cold-load plus generation can exceed 30s.
    llm = LLMClient(timeout=120.0)
    cases = [json.loads(l) for l in FIXTURE.read_text(encoding="utf-8").splitlines() if l.strip()]
    caught = {"lexical": [0, 0], "grammar": [0, 0], "register": [0, 0]}
    false_positives = 0
    conn = connect(":memory:"); init_db(conn); seed_scenarios(conn)
    for i, case in enumerate(cases, start=1):
        conn.execute(
            "INSERT INTO attempts(task_id, started_at, transcript_json) VALUES (?, 't', ?)",
            (TASK_BY_REGISTER[case["register"]],
             json.dumps([{"role": "user", "content": case["utterance"]}],
                        ensure_ascii=False),))
        conn.commit()
        try:
            result = await grade_attempt(conn, attempt_id=i, llm=llm)
        except LLMUnavailable:
            print("Ollama unreachable; start it and re-run."); return 2
        errs = result["errors"]
        hit = any(case["wrong"] in (e["learner_form"] or "") or
                  case["right"] in (e["corrected_form"] or "") for e in errs)
        caught[case["planted_type"]][1] += 1
        caught[case["planted_type"]][0] += int(hit)
        false_positives += max(0, len(errs) - 1)
        print(f"[{i:02d}] {'HIT ' if hit else 'MISS'} {case['planted_type']}: {case['utterance']}")
    for t, (h, n) in caught.items():
        print(f"{t}: {h}/{n}")
    lex_rate = caught["lexical"][0] / max(caught["lexical"][1], 1)
    fp_per = false_positives / len(cases)
    print(f"lexical catch rate: {lex_rate:.0%} (gate >= 80%)")
    print(f"extra flags per transcript: {fp_per:.2f} (gate <= 1.0)")
    return 0 if lex_rate >= 0.8 and fp_per <= 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
