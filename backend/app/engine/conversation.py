import json
import logging
import re
from datetime import UTC, datetime

from app.engine.coverage import CONVERSATION_MIN, check_coverage, known_lemma_set
from app.engine.morphology import content_lemmas
from app.engine.scenarios import scripted_reply
from app.speech.llm import LLMUnavailable

MAX_RETRIES = 2

THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def _too_long(text):
    return sum(text.count(c) for c in "。！？!?") > 2

SYSTEM_TEMPLATE = """{persona}
ルール:
- 返事は一文か二文だけ。短く。
- とても簡単な言葉だけを使う。日本語能力試験のN5からN3の言葉。
- 学習者が間違えても、直接指摘しない。正しい形でさりげなく言い直す。
- 次の言葉をできれば会話に入れる: {targets}
- 常に{register_label}で話す。
"""

REGISTER_LABELS = {"casual": "タメ口(友達言葉)", "polite": "丁寧語(です・ます)",
                   "keigo": "ビジネス敬語"}

SIMPLIFY_PROMPT = ("次の返事を、とても簡単な言葉だけで言い直してください。"
                   "意味は同じままで、一文か二文で。返事だけを書いてください。\n\n{reply}")


def _conversation_task(conn, task_id):
    task = conn.execute("SELECT * FROM conversation_tasks WHERE id=? AND hidden=0",
                        (task_id,)).fetchone()
    if task is None:
        raise KeyError(f"no conversation task {task_id}")
    return task


class Conversation:
    def __init__(self, conn, task_id, llm, target_items=None, target_ids=None):
        ids = list(target_ids or [])
        self._prepare(conn, task_id, llm, ids, target_items)
        opening = {"role": "assistant", "content": self.task["opening"]}
        self.messages.append(opening)
        cur = conn.execute(
            "INSERT INTO attempts(task_id, started_at, transcript_json, target_item_ids)"
            " VALUES (?,?,?,?)",
            (task_id, datetime.now(UTC).isoformat(),
             json.dumps([opening], ensure_ascii=False), json.dumps(ids)))
        conn.commit()
        self.attempt_id = cur.lastrowid

    def _prepare(self, conn, task_id, llm, ids, target_items=None):
        self.conn, self.llm = conn, llm
        self.task = _conversation_task(conn, task_id)
        self.known = known_lemma_set(conn)
        targets = dict.fromkeys(target_items or [])
        for word_id in ids:
            row = conn.execute("SELECT expression FROM vocab_items WHERE id=?", (word_id,)).fetchone()
            if row:
                targets[row["expression"]] = None
        self.allowed_new = {lemma for word in targets for lemma in content_lemmas(word)}
        prompt = SYSTEM_TEMPLATE.format(
            persona=self.task["persona"],
            targets="、".join(targets) or "(なし)",
            register_label=REGISTER_LABELS[self.task["register"]])
        self.messages = [{"role": "system", "content": prompt}]

    @classmethod
    def resume(cls, conn, attempt_id, llm):
        row = conn.execute(
            "SELECT * FROM attempts WHERE id=? AND finished_at IS NULL",
            (attempt_id,)).fetchone()
        if row is None:
            raise KeyError(f"no open attempt {attempt_id}")
        self = cls.__new__(cls)
        self._prepare(conn, row["task_id"], llm, json.loads(row["target_item_ids"]))
        self.messages.extend(json.loads(row["transcript_json"]))
        self.attempt_id = attempt_id
        return self

    def _persist(self):
        transcript = [m for m in self.messages if m["role"] != "system"]
        self.conn.execute("UPDATE attempts SET transcript_json=? WHERE id=?",
                          (json.dumps(transcript, ensure_ascii=False), self.attempt_id))
        self.conn.commit()

    def _fallback_line(self, user_text):
        lines = json.loads(self.task["fallback_lines"])
        n_assistant = sum(1 for m in self.messages if m["role"] == "assistant")
        return scripted_reply(self.task['title'], lines, n_assistant - 1, user_text)

    async def turn(self, user_text):
        self.messages.append({"role": "user", "content": user_text})
        reply, fallback = None, False
        try:
            candidate = await self.llm.chat(self.messages)
            candidate = THINK_RE.sub("", candidate).strip()
            for attempt in range(MAX_RETRIES + 1):
                result = check_coverage(candidate, self.known,
                                        self.allowed_new, CONVERSATION_MIN)
                if result["passes"] and not _too_long(candidate):
                    reply = candidate.strip()
                    break
                if attempt == MAX_RETRIES:
                    logging.getLogger(__name__).warning(
                        'Conversation retries exhausted: coverage=%.3f too_long=%s',
                        result['ratio'], _too_long(candidate))
                    break
                candidate = await self.llm.chat(
                    self.messages + [{"role": "user",
                                      "content": SIMPLIFY_PROMPT.format(reply=candidate)}])
                candidate = THINK_RE.sub("", candidate).strip()
        except LLMUnavailable:
            pass
        if reply is None:
            reply, fallback = self._fallback_line(user_text), True
        self.messages.append({"role": "assistant", "content": reply})
        self._persist()
        return {"text": reply, "fallback": fallback}

    def finish(self):
        self.conn.execute("UPDATE attempts SET finished_at=? WHERE id=?",
                          (datetime.now(UTC).isoformat(), self.attempt_id))
        self.conn.commit()
        return self.attempt_id
