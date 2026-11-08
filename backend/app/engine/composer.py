import random
from datetime import datetime, timezone
from app.engine.settings import get_setting
from app.engine.settings import week_start_utc


def pick_register(conn, now=None):
    # Weekly register mix (spec section 7, default 60/25/15): choose the
    # register with the largest deficit against its target share this ISO week.
    mix = get_setting(conn, "register_mix")
    now = now or datetime.now(timezone.utc)
    week_start = week_start_utc(conn, now).isoformat()
    rows = conn.execute(
        "SELECT t.register, COUNT(*) AS c FROM attempts a"
        " JOIN conversation_tasks t ON t.id = a.task_id"
        " WHERE a.started_at >= ? AND t.hidden = 0 GROUP BY t.register",
        (week_start,)).fetchall()
    counts = {r["register"]: r["c"] for r in rows}
    total = sum(counts.values())
    return max(mix, key=lambda reg: mix[reg] - (counts.get(reg, 0) / total if total else 0.0))


def pick_task(conn, register, rng=None):
    rows = conn.execute(
        "SELECT id, title, register, task_type FROM conversation_tasks"
        " WHERE hidden = 0 AND register = ?", (register,)).fetchall()
    return dict((rng or random).choice(rows))


def select_targets(conn, n=5, now=None):
    # Spec section 5: conversation targets are today's/recent SRS additions plus
    # fumbled items. Due production rows (grader-fed errors) come first, then
    # the most recent recognition additions. knowledge_state has no created_at;
    # row id order is insertion order and is the recency signal available.
    now = now or datetime.now(timezone.utc)
    targets, seen = [], set()
    for r in conn.execute(
            "SELECT ks.item_id, v.expression FROM knowledge_state ks"
            " JOIN vocab_items v ON v.id = CAST(ks.item_id AS INTEGER)"
            " WHERE ks.item_type='vocab' AND ks.direction='production' AND ks.due <= ?"
            " ORDER BY ks.due LIMIT ?", (now.isoformat(), n)):
        targets.append({"id": int(r["item_id"]), "expression": r["expression"]})
        seen.add(r["item_id"])
    for r in conn.execute(
            "SELECT ks.item_id, v.expression FROM knowledge_state ks"
            " JOIN vocab_items v ON v.id = CAST(ks.item_id AS INTEGER)"
            " WHERE ks.item_type='vocab' AND ks.direction='recognition'"
            " ORDER BY ks.id DESC LIMIT ?", (n * 2,)):
        if len(targets) >= n:
            break
        if r["item_id"] not in seen:
            targets.append({"id": int(r["item_id"]), "expression": r["expression"]})
            seen.add(r["item_id"])
    return targets
