import json

from fsrs import Card

from app.engine.fsrs_scheduler import save_card
from app.speech.llm import LLMUnavailable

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

    if not isinstance(raw, dict) or not isinstance(raw.get("register_ok"), bool):
        raise LLMUnavailable("Invalid grade")
    errors = raw.get("errors")
    if not isinstance(errors, list) or len(errors) > MAX_ERRORS:
        raise LLMUnavailable("Invalid corrections")
    for error in errors:
        if (not isinstance(error, dict) or not isinstance(error.get("type"), str)
                or error["type"] not in VALID_TYPES):
            raise LLMUnavailable("Invalid correction")
        for key in ("learner_form", "corrected_form", "note"):
            text = error.get(key)
            if not isinstance(text, str) or not text.strip():
                raise LLMUnavailable("Invalid correction")
            # JSON escapes can decode to lone surrogates that SQLite cannot store.
            try:
                text.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise LLMUnavailable("Invalid correction text") from exc
    errors.sort(key=lambda e: e["type"] != "lexical")

    stored = []
    with conn:
        for e in errors:
            cur = conn.execute(
                "INSERT INTO error_records(attempt_id, error_type, learner_form,"
                " corrected_form, note) VALUES (?,?,?,?,?)",
                (attempt_id, e["type"], e["learner_form"], e["corrected_form"], e["note"]))
            stored.append({"id": cur.lastrowid, "vocab_item_id": None, "type": e["type"],
                           "learner_form": e["learner_form"], "corrected_form": e["corrected_form"],
                           "note": e["note"]})
    return {"errors": stored, "register_ok": raw["register_ok"]}


def accept_error(conn, error_id):
    with conn:
        row = conn.execute(
            "UPDATE error_records SET accepted=1 WHERE id=? AND accepted=0 RETURNING id",
            (error_id,)).fetchone()
        if row is not None:
            save_card(conn, "correction", str(row["id"]), "production", Card(), commit=False)
        elif conn.execute("SELECT 1 FROM error_records WHERE id=?", (error_id,)).fetchone() is None:
            raise KeyError(f"no error record {error_id}")
