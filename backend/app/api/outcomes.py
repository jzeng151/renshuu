"""Optional learner self-checks for conversation tasks."""
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/api")


class OutcomeBody(BaseModel):
    outcome: Literal["independent", "with_help", "not_yet"]


@router.put("/attempts/{attempt_id}/outcome")
async def save_outcome(attempt_id: int, body: OutcomeBody, request: Request):
    conn = request.app.state.conn
    attempt = conn.execute(
        "SELECT a.finished_at, a.transcript_json FROM attempts a"
        " JOIN conversation_tasks t ON t.id = a.task_id"
        " WHERE a.id = ? AND t.hidden = 0", (attempt_id,)).fetchone()
    if attempt is None:
        raise HTTPException(404, "no such conversation attempt")
    if not attempt["finished_at"]:
        raise HTTPException(409, "conversation is still open")
    turns = json.loads(attempt["transcript_json"])
    if not any(turn["role"] == "user" and turn["content"].strip() for turn in turns):
        raise HTTPException(409, "conversation has no learner replies")

    with conn:
        conn.execute(
            "INSERT INTO conversation_outcomes(attempt_id, outcome) VALUES (?, ?)"
            " ON CONFLICT(attempt_id) DO UPDATE SET outcome=excluded.outcome",
            (attempt_id, body.outcome))
    return {"outcome": body.outcome}


@router.get("/outcomes")
async def outcomes(request: Request):
    rows = request.app.state.conn.execute("""
        SELECT t.id AS task_id, t.title,
               SUM(o.outcome = 'independent') AS independent,
               SUM(o.outcome = 'with_help') AS with_help,
               SUM(o.outcome = 'not_yet') AS not_yet
        FROM conversation_outcomes o
        JOIN attempts a ON a.id = o.attempt_id
        JOIN conversation_tasks t ON t.id = a.task_id
        WHERE t.hidden = 0
        GROUP BY t.id, t.title ORDER BY t.id
    """)
    return [dict(row) for row in rows]
