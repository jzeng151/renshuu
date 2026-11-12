import json
from app.engine.fsrs_scheduler import review_item
from app.engine.morphology import content_lemmas

GRADER_SYSTEM = """あなたは日本語の先生です。学習者の発話だけを添削します。
次のJSONだけを出力してください:
{"errors": [{"type": "lexical|grammar|register", "learner_form": "...",
"corrected_form": "...", "note": "短い説明"}], "register_ok": true|false}
ルール:
- 語彙の間違い(lexical)を最優先で見つける。
- 会話の場面に合わない丁寧さはregister。
- 間違いがなければ errors は空のリスト。
- 最大5件まで。学習者の発話にある表現だけを指摘する。
"""

VALID_TYPES = {"lexical", "grammar", "register"}
MAX_ERRORS = 5

# Passed to Ollama as a structured-output schema. Kept a pure literal so the
# benchmark harness (backend/scripts/japanese_benchmark.py) can read it.
GRADER_SCHEMA = {
    "type": "object",
    "required": ["errors", "register_ok"],
    "properties": {
        "errors": {
            "type": "array",
            "maxItems": 5,
            "items": {
                "type": "object",
                "required": ["type", "learner_form", "corrected_form", "note"],
                "properties": {
                    "type": {"type": "string", "enum": ["lexical", "grammar", "register"]},
                    "learner_form": {"type": "string"},
                    "corrected_form": {"type": "string"},
                    "note": {"type": "string"},
                },
            },
        },
        "register_ok": {"type": "boolean"},
    },
}


def _match_vocab_item(conn, learner_form):
    for lemma in content_lemmas(learner_form):
        # unidic-lite loanword lemmas carry a "-gloss" suffix (オペラ-opera);
        # vocab expressions do not, so try the stripped form too.
        for candidate in (lemma, lemma.split("-")[0]):
            row = conn.execute(
                "SELECT id FROM vocab_items WHERE expression=? LIMIT 1",
                (candidate,)).fetchone()
            if row:
                return row["id"]
    return None


async def grade_attempt(conn, attempt_id, llm):
    attempt = conn.execute("SELECT * FROM attempts WHERE id=?", (attempt_id,)).fetchone()
    if attempt is None:
        raise KeyError(f"no attempt {attempt_id}")
    task = conn.execute("SELECT * FROM conversation_tasks WHERE id=?",
                        (attempt["task_id"],)).fetchone()
    transcript = json.loads(attempt["transcript_json"])
    learner_turns = "\n".join(m["content"] for m in transcript if m["role"] == "user")
    if not learner_turns:
        return {"errors": [], "register_ok": True}
    scene = f"場面: {task['title']} / 期待される話し方: {task['register']}"
    raw = await llm.chat_json([
        {"role": "system", "content": GRADER_SYSTEM},
        {"role": "user", "content": f"{scene}\n\n学習者の発話:\n{learner_turns}"}],
        schema=GRADER_SCHEMA)

    errors = []
    raw_errors = raw.get("errors") if isinstance(raw, dict) else None
    if isinstance(raw_errors, list):
        for e in raw_errors[:MAX_ERRORS]:
            if (isinstance(e, dict) and e.get("type") in VALID_TYPES
                    and e.get("learner_form") and e.get("corrected_form")):
                errors.append(e)
    # lexical first, per the evidence on feedback effectiveness
    errors.sort(key=lambda e: 0 if e["type"] == "lexical" else 1)

    stored = []
    for e in errors:
        vid = _match_vocab_item(conn, e["learner_form"]) if e["type"] == "lexical" else None
        cur = conn.execute(
            "INSERT INTO error_records(attempt_id, error_type, learner_form,"
            " corrected_form, note, vocab_item_id) VALUES (?,?,?,?,?,?)",
            (attempt_id, e["type"], e["learner_form"], e["corrected_form"],
             e.get("note"), vid))
        stored.append({**e, "id": cur.lastrowid, "vocab_item_id": vid})
    conn.commit()
    return {"errors": stored,
            "register_ok": bool(raw.get("register_ok", True)) if isinstance(raw, dict) else True}


def accept_error(conn, error_id):
    row = conn.execute("SELECT * FROM error_records WHERE id=?", (error_id,)).fetchone()
    if row is None:
        raise KeyError(f"no error record {error_id}")
    if row["accepted"]:
        return
    if row["vocab_item_id"] is not None:
        review_item(conn, "vocab", str(row["vocab_item_id"]), "production", rating=1)
    conn.execute("UPDATE error_records SET accepted=1 WHERE id=?", (error_id,))
    conn.commit()
