import json
import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from fsrs import Card
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from app.engine.fsrs_scheduler import review_item, due_items, save_card
from app.engine.placement import _seeded_card
from app.engine.kanji_order import next_lessons, projected_daily_reviews
from app.engine import placement
from app.engine.conversation import Conversation
from app.engine.fluency import aggregate_metrics
from app.engine.grader import grade_attempt, accept_error
from app.engine.settings import get_setting, local_date, set_setting
from app.engine.furigana import annotate, known_kanji_set
from app.engine.known_set import known_vocab_ids
from app.engine.morphology import pitch_accent
from app.engine.romaji import kana_to_romaji, romanize
from app.engine.input_gen import generate_passage
from app.engine.lesson_content import LESSONS
from app.engine import vocab_lessons
from app.engine.composer import pick_register, pick_task, select_targets
from app.engine.scenarios import RETELL_TITLE
from app.speech import asr
from app.speech.llm import LLMUnavailable
from app.speech.tts import TTSUnavailable

router = APIRouter(prefix="/api")

DEFAULT_KANJIVG_DIR = (Path(__file__).resolve().parents[3] / "data" / "sources"
                       / "kanjivg" / "kanji")


def _kanjivg_dir():
    # Resolved per request, not at import time, so a test fixture's
    # monkeypatch.setenv works even when this module is already imported.
    return Path(os.environ.get("KANJIVG_DIR", DEFAULT_KANJIVG_DIR))


class AnswerBody(BaseModel):
    item_type: Literal["vocab", "kanji", "grammar", "component", "correction"]
    item_id: str
    direction: Literal["recognition", "production"]
    rating: Literal[1, 2, 3, 4]
    request_id: str | None = Field(None, min_length=1, max_length=100)


class PlacementStartBody(BaseModel):
    per_level: int = Field(60, ge=1, le=60)


class PlacementAnswerBody(BaseModel):
    index: int
    known: bool
    choice: int | None = None


class ConversationStartBody(BaseModel):
    task_id: int
    target_items: list[str] = []
    target_ids: list[int] = []


class TurnBody(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class MetricsBody(BaseModel):
    segments: list[list[dict]]  # one word list per push-to-talk recording


class AcceptBody(BaseModel):
    error_id: int


class SettingBody(BaseModel):
    value: object


class FuriganaBody(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    vocab_ids: list[int] = Field(default_factory=list, max_length=5)
    furigana_mode: Literal["all", "unknown", "off"] = "unknown"
    romaji_mode: Literal["all", "unknown", "off"] = "unknown"


class GrammarBody(BaseModel):
    pattern: str = Field(min_length=1, max_length=100)
    jlpt_level: Literal[1, 2, 3, 4, 5]
    explanation: str = Field(min_length=1, max_length=1000)
    examples: list[str] = []


class ChecklistBody(BaseModel):
    known_ids: list[int]


class LessonItem(BaseModel):
    kind: Literal["component", "kanji"]
    target: str = Field(min_length=1, max_length=2)


class LessonsCompleteBody(BaseModel):
    lessons: list[LessonItem]


class VocabSelection(BaseModel):
    task_id: int = Field(gt=0)
    target_ids: list[int] = Field(min_length=1, max_length=vocab_lessons.WORDS_PER_LESSON)


class DeckSelection(BaseModel):
    level: int = Field(ge=1, le=5)
    target_ids: list[int] = Field(min_length=1, max_length=vocab_lessons.WORDS_PER_LESSON)


class SessionLogBody(BaseModel):
    srs_min: float = Field(ge=0)
    input_min: float = Field(ge=0)
    conversation_min: float = Field(ge=0)
    fluency_min: float = Field(ge=0)


@router.get("/grammar")
async def grammar_list(request: Request):
    rows = request.app.state.conn.execute(
        "SELECT id, pattern, jlpt_level, explanation, examples FROM grammar_points"
        " ORDER BY jlpt_level DESC, id").fetchall()
    return [{**dict(r), "examples": json.loads(r["examples"]),
             "pattern_romaji": romanize(r["pattern"]),
             "examples_romaji": [romanize(e) for e in json.loads(r["examples"])]}
            for r in rows]


@router.post("/grammar")
async def grammar_add(body: GrammarBody, request: Request):
    conn = request.app.state.conn
    try:
        cur = conn.execute(
            "INSERT INTO grammar_points(pattern, jlpt_level, explanation, examples)"
            " VALUES (?,?,?,?)",
            (body.pattern, body.jlpt_level, body.explanation,
             json.dumps(body.examples, ensure_ascii=False)))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "pattern already exists")
    conn.commit()
    return {"id": cur.lastrowid}


@router.post("/grammar/checklist")
async def grammar_checklist(body: ChecklistBody, request: Request):
    # First-run coarse placement (spec section 7): marking a group known seeds
    # a Review-state card, same seeding shape as vocab placement. Replay-safe:
    # an existing row for the item is left untouched.
    conn = request.app.state.conn
    now = datetime.now(timezone.utc)
    seeded = 0
    for gid in body.known_ids:
        if conn.execute("SELECT 1 FROM grammar_points WHERE id=?", (gid,)).fetchone() is None:
            continue
        if conn.execute("SELECT 1 FROM knowledge_state WHERE item_type='grammar'"
                        " AND item_id=? AND direction='recognition'",
                        (str(gid),)).fetchone():
            continue
        save_card(conn, "grammar", str(gid), "recognition",
                  _seeded_card(now, gid), commit=False)
        seeded += 1
    conn.commit()
    return {"seeded": seeded}


@router.post("/furigana")
async def furigana(body: FuriganaBody, request: Request):
    conn = request.app.state.conn
    known = known_kanji_set(conn)
    readings = {}
    if body.vocab_ids:
        marks = ','.join('?' for _ in body.vocab_ids)
        readings = dict(conn.execute(
            f"SELECT expression, reading FROM vocab_items WHERE id IN ({marks})"
            " AND reading<>'' GROUP BY expression HAVING COUNT(*)=1", tuple(map(str, body.vocab_ids))))
    tokens = annotate(body.text, known, body.furigana_mode, readings)
    romaji = ""
    if body.romaji_mode == "all":
        romaji = romanize(body.text, readings)
    elif body.romaji_mode == "unknown":
        romaji_tokens = tokens if body.furigana_mode == 'unknown' else annotate(body.text, known, 'unknown', readings)
        romaji = " ".join(kana_to_romaji(t["ruby"]) for t in romaji_tokens if t["ruby"])
    return {"tokens": tokens, "romaji": romaji}


@router.get("/items/{item_type}/{item_id}")
async def item_detail(item_type: str, item_id: str, request: Request):
    conn = request.app.state.conn
    if item_type == "vocab":
        row = conn.execute("SELECT * FROM vocab_items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such vocab item")
        return {"item_type": "vocab", "expression": row["expression"],
                "reading": row["reading"], "meaning": vocab_lessons.study_meaning(row),
                "romaji": kana_to_romaji(row["reading"]),
                "jlpt_level": row["jlpt_level"],
                "pitch_accent": pitch_accent(row["expression"], row["reading"]),
                "furigana": annotate(row["expression"], known_kanji_set(conn),
                                     readings={row["expression"]: row["reading"]})}
    if item_type == "kanji":
        row = conn.execute("SELECT * FROM kanji_items WHERE kanji=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such kanji")
        known = known_vocab_ids(conn)
        unlocked = [dict(r) for r in conn.execute(
            "SELECT id, expression, reading, meaning FROM vocab_items"
            " WHERE instr(expression, ?) > 0", (item_id,))
            if str(r["id"]) in known][:10]
        for u in unlocked:
            u.pop("id")
            u["romaji"] = kana_to_romaji(u["reading"])
        on_readings = json.loads(row["on_readings"])
        kun_readings = json.loads(row["kun_readings"])
        return {"item_type": "kanji", "kanji": row["kanji"],
                "meanings": json.loads(row["meanings"]),
                "on_readings": on_readings,
                "kun_readings": kun_readings,
                "on_romaji": [kana_to_romaji(r) for r in on_readings],
                "kun_romaji": [kana_to_romaji(r) for r in kun_readings],
                "components": json.loads(row["components"]),
                "strokes": row["strokes"], "unlocked_vocab": unlocked}
    if item_type == "grammar":
        row = conn.execute("SELECT * FROM grammar_points WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such grammar point")
        examples = json.loads(row["examples"])
        return {"item_type": "grammar", "pattern": row["pattern"],
                "jlpt_level": row["jlpt_level"], "explanation": row["explanation"],
                "examples": examples,
                "pattern_romaji": romanize(row["pattern"]),
                "examples_romaji": [romanize(e) for e in examples]}
    if item_type == "component":
        row = conn.execute("SELECT * FROM components WHERE component=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "no such component")
        return {"item_type": "component", "component": row["component"],
                "strokes": row["strokes"], "meanings": json.loads(row["meanings"])}
    if item_type == "correction":
        row = conn.execute(
            "SELECT e.learner_form, e.corrected_form, e.note, e.error_type,"
            " t.title AS scene, t.register FROM error_records e"
            " JOIN attempts a ON a.id=e.attempt_id"
            " JOIN conversation_tasks t ON t.id=a.task_id"
            " WHERE e.accepted=1 AND e.id=:id AND CAST(e.id AS TEXT)=:id",
            {"id": item_id}).fetchone()
        if row is None:
            raise HTTPException(404, "no such correction")
        return {"item_type": "correction", **dict(row)}
    raise HTTPException(422, "unknown item type")


@router.get("/settings/{key}")
async def settings_get(key: str, request: Request):
    try:
        return {"key": key, "value": get_setting(request.app.state.conn, key)}
    except KeyError:
        raise HTTPException(404, "no such setting")


@router.put("/settings/{key}")
async def settings_put(key: str, body: SettingBody, request: Request):
    if key == "kanji_pace":
        if not isinstance(body.value, int) or not (3 <= body.value <= 15):
            raise HTTPException(422, "kanji_pace must be an integer 3-15")
    if key in ("furigana_mode", "romaji_mode") and body.value not in ("all", "unknown", "off"):
        raise HTTPException(422, f"{key} must be all, unknown, or off")
    if key == "tts_speed" and (isinstance(body.value, bool) or
                               not isinstance(body.value, (int, float)) or
                               not 0.5 <= body.value <= 1.5):
        raise HTTPException(422, "tts_speed must be a number from 0.5 to 1.5")
    if key == "tts_speaker" and (isinstance(body.value, bool) or
                                 not isinstance(body.value, int) or body.value < 0):
        raise HTTPException(422, "tts_speaker must be a nonnegative integer")
    if key == "timezone":
        if not isinstance(body.value, str):
            raise HTTPException(422, "timezone must be an IANA timezone")
        try:
            ZoneInfo(body.value)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "timezone must be an IANA timezone")
    try:
        set_setting(request.app.state.conn, key, body.value)
    except KeyError:
        raise HTTPException(404, "no such setting")
    return {"ok": True}


@router.get("/reviews/due")
async def get_due(request: Request, limit: int = Query(50, gt=0, le=500),
                  recall: list[int] | None = Query(None, max_length=vocab_lessons.WORDS_PER_LESSON)):
    return due_items(request.app.state.conn, limit=limit, recall=recall or ())


@router.post("/reviews/answer")
async def post_answer(body: AnswerBody, request: Request):
    if body.item_type == "correction":
        if body.direction != "production":
            raise HTTPException(422, "corrections are production only")
        # review_item can create missing cards. Only acceptance may do that here.
        card = request.app.state.conn.execute(
            "SELECT 1 FROM knowledge_state k JOIN error_records e ON e.id=k.item_id"
            " WHERE k.item_type='correction' AND k.item_id=? AND k.direction='production'"
            " AND e.accepted=1", (body.item_id,)).fetchone()
        if card is None:
            raise HTTPException(404, "no such correction card")
    try:
        return review_item(request.app.state.conn, body.item_type, body.item_id,
                           body.direction, body.rating, request_id=body.request_id)
    except ValueError as error:
        raise HTTPException(409, str(error))


@router.post("/placement/start")
async def placement_start(body: PlacementStartBody, request: Request):
    sid, items, resumed = placement.start_or_resume(
        request.app.state.conn, per_level=body.per_level)
    state = placement.session_state(items)
    if state["done"]:
        return {"session_id": sid, "resumed": resumed, "result":
                placement.finish_session(request.app.state.conn, sid)}
    state.update({"session_id": sid, "resumed": resumed})
    return state


@router.post("/placement/{sid}/answer")
async def placement_answer(sid: int, body: PlacementAnswerBody, request: Request):
    try:
        state = placement.answer(request.app.state.conn, sid, body.index,
                                 body.known, body.choice)
    except KeyError:
        raise HTTPException(404, "no such placement session")
    except ValueError as error:
        raise HTTPException(409, str(error))
    except IndexError:
        raise HTTPException(422, "answer index out of range")
    if state["done"]:
        state["result"] = placement.finish_session(request.app.state.conn, sid)
    state["session_id"] = sid
    return state


@router.post("/placement/{sid}/finish")
async def placement_finish(sid: int, request: Request):
    try:
        return placement.finish_session(request.app.state.conn, sid)
    except KeyError:
        raise HTTPException(404, "no such placement session")
    except ValueError as error:
        raise HTTPException(409, str(error))


@router.get("/lessons/kanji/next")
async def kanji_next(request: Request, n: int = 7):
    return next_lessons(request.app.state.conn, n=n)


@router.get("/lessons/kanji/pace_preview")
async def pace_preview(pace: int = Query(ge=3, le=15)):
    return {"pace": pace,
            "projected_kanji_reviews_per_day": projected_daily_reviews(pace)}


@router.get("/kanji/{char}/svg")
async def kanji_svg(char: str):
    if len(char) != 1:
        raise HTTPException(422, "one character")
    p = _kanjivg_dir() / f"{ord(char):05x}.svg"
    if not p.exists():
        raise HTTPException(404, "no stroke data for this kanji")
    return FileResponse(p, media_type="image/svg+xml")


@router.post("/lessons/complete")
async def lessons_complete(body: LessonsCompleteBody, request: Request):
    # Plan 1 review note honored here: components are marked taught on lesson
    # COMPLETION, never at queue time (next_lessons keeps commit_taught=False).
    conn = request.app.state.conn
    for l in body.lessons:
        if l.kind == "component":
            conn.execute("UPDATE components SET taught=1 WHERE component=?", (l.target,))
        else:
            for direction in ("recognition", "production"):  # meaning card, reading card
                if conn.execute(
                        "SELECT 1 FROM knowledge_state WHERE item_type='kanji'"
                        " AND item_id=? AND direction=?",
                        (l.target, direction)).fetchone():
                    continue
                save_card(conn, "kanji", l.target, direction, Card(), commit=False)
    conn.commit()
    return {"ok": True}


@router.get("/conversation/tasks")
async def conversation_tasks(request: Request):
    rows = request.app.state.conn.execute(
        "SELECT id, title, register, task_type FROM conversation_tasks"
        " WHERE hidden=0").fetchall()
    return [{**dict(r), "title_romaji": romanize(r["title"])} for r in rows]


@router.post("/conversation/start")
async def conversation_start(body: ConversationStartBody, request: Request):
    try:
        convo = Conversation(request.app.state.conn, body.task_id,
                             request.app.state.llm, target_items=body.target_items,
                             target_ids=body.target_ids)
    except KeyError:
        raise HTTPException(404, "no such conversation task")
    cid = convo.attempt_id
    request.app.state.conversations[cid] = convo
    return {"conversation_id": cid, "opening": convo.task["opening"],
            "goal": LESSONS.get(convo.task["title"], {}).get("goal"),
            "opening_romaji": romanize(convo.task["opening"]),
            "register": convo.task["register"], "known_words": len(convo.known)}


def _active_conversation(request, cid):
    # Falls back to rebuilding from the persisted attempt, so a backend restart
    # mid-conversation no longer strands the session (Plan 2 deferral).
    convo = request.app.state.conversations.get(cid)
    if convo is None:
        try:
            convo = Conversation.resume(request.app.state.conn, cid,
                                        request.app.state.llm)
        except KeyError:
            return None
        request.app.state.conversations[cid] = convo
    return convo


@router.post("/conversation/{cid}/turn")
async def conversation_turn(cid: int, body: TurnBody, request: Request):
    convo = _active_conversation(request, cid)
    if convo is None:
        raise HTTPException(404, "no such active conversation")
    result = await convo.turn(body.text)
    return {**result, "romaji": romanize(result["text"]),
            "learner_romaji": romanize(body.text)}


@router.post("/conversation/{cid}/finish")
async def conversation_finish(cid: int, request: Request):
    convo = _active_conversation(request, cid)
    if convo is None:
        # A saved finish may have lost its HTTP response. Replay the receipt,
        # not the write, and never treat a fluency retell as a conversation.
        finished = request.app.state.conn.execute(
            "SELECT a.id FROM attempts a JOIN conversation_tasks t ON a.task_id=t.id"
            " WHERE a.id=? AND a.finished_at IS NOT NULL AND t.hidden=0", (cid,)).fetchone()
        if finished is not None:
            return {"attempt_id": finished["id"]}
        raise HTTPException(404, "no such active conversation")
    attempt_id = convo.finish()
    request.app.state.conversations.pop(cid, None)
    return {"attempt_id": attempt_id}


@router.get("/dashboard")
async def dashboard(request: Request):
    conn = request.app.state.conn
    now = datetime.now(timezone.utc)
    user_zone = ZoneInfo(get_setting(conn, "timezone"))
    since = (now - timedelta(days=28)).isoformat()  # 4-week rolling, spec 1
    fluency = []
    for row in conn.execute(
        "SELECT a.started_at, f.morae_per_min,"
        " f.mid_clause_pauses_per_min, f.self_repairs"
        " FROM fluency_metrics f JOIN attempts a ON a.id = f.attempt_id"
        " WHERE a.started_at >= ? ORDER BY a.started_at", (since,)):
        item = dict(row)
        started_at = datetime.fromisoformat(item.pop("started_at"))
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        item["date"] = started_at.astimezone(user_zone).date().isoformat()
        fluency.append(item)
    known_vocab = len(known_vocab_ids(conn))
    kanji_learned = conn.execute(
        "SELECT COUNT(DISTINCT item_id) FROM knowledge_state WHERE item_type='kanji'"
    ).fetchone()[0]
    components_taught = conn.execute(
        "SELECT COUNT(*) FROM components WHERE taught=1").fetchone()[0]
    today = now.astimezone(user_zone).date()
    week_start = (today - timedelta(days=today.weekday())).isoformat()
    wk = conn.execute(
        "SELECT COALESCE(SUM(srs_min),0) s, COALESCE(SUM(input_min),0) i,"
        " COALESCE(SUM(conversation_min),0) c, COALESCE(SUM(fluency_min),0) f"
        " FROM sessions WHERE date >= ?", (week_start,)).fetchone()
    return {
        "fluency": fluency,
        "known_vocab": known_vocab,
        "kanji_learned": kanji_learned,
        "components_taught": components_taught,
        # spec section 6 milestones
        "milestones": {"components": 253, "n5_n4_kanji": 245, "n3_kanji": 612},
        "week_minutes": {"srs": wk["s"], "input": wk["i"],
                         "conversation": wk["c"], "fluency": wk["f"]},
    }


def _visible_task(conn, task_id):
    row = conn.execute(
        "SELECT id, title, register, task_type FROM conversation_tasks WHERE id=? AND hidden=0",
        (task_id,)).fetchone()
    if not row:
        raise HTTPException(404, "no such scenario")
    return dict(row)


@router.get("/lessons/deck")
async def deck_lesson(request: Request, level: int = Query(ge=1, le=5)):
    return vocab_lessons.plan_deck(request.app.state.conn, level)


@router.post("/lessons/deck/complete")
async def deck_complete(body: DeckSelection, request: Request):
    try:
        vocab_lessons.complete_deck(request.app.state.conn, body.level, body.target_ids)
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"ok": True}


@router.post("/lessons/vocab/complete")
async def vocab_complete(body: VocabSelection, request: Request):
    conn = request.app.state.conn
    task = _visible_task(conn, body.task_id)
    try:
        vocab_lessons.complete_lesson(conn, LESSONS[task["title"]], body.target_ids)
    except KeyError:
        raise HTTPException(404, "no lesson for this scenario")
    except ValueError as error:
        raise HTTPException(422, str(error))
    return {"ok": True}


@router.get("/session/plan")
async def session_plan(request: Request, minutes: int = Query(40, ge=10, le=120),
                       task_id: int | None = None):
    conn = request.app.state.conn
    # four strands (spec section 5); deliberate study is capped at its quarter
    # by construction and is the first block to shrink when time is short
    block = minutes / 4
    pace = get_setting(conn, "kanji_pace")
    retell = conn.execute("SELECT id FROM conversation_tasks WHERE title=?",
                          (RETELL_TITLE,)).fetchone()
    task = (_visible_task(conn, task_id) if task_id is not None
            else pick_task(conn, pick_register(conn)))
    content = LESSONS.get(task["title"])
    lesson = vocab_lessons.plan_lesson(conn, content) if content else None
    if lesson:
        targets = vocab_lessons.practice_targets(conn, content, lesson["words"])
        if lesson["words"]:
            lesson["previous"] = vocab_lessons.practice_targets(conn, content, [])
    else:
        targets = select_targets(conn)
    return {
        "lesson": lesson,
        "block_minutes": block,
        "srs": {"due_count": len(due_items(conn, limit=500)),
                "lessons": next_lessons(conn, n=pace)},
        "conversation": {"task": {**task, "title_romaji": romanize(task["title"])},
                         "targets": [{**t, "romaji": kana_to_romaji(t["reading"]) if "reading" in t
                                      else romanize(t["expression"])}
                                     for t in targets]},
        "fluency": {"timers": [120, 90, 60]},  # 4/3/2, spec section 5
        "retell_task_id": retell["id"],
    }


@router.post("/session/log")
async def session_log(body: SessionLogBody, request: Request):
    conn = request.app.state.conn
    conn.execute(
        "INSERT INTO sessions(date, srs_min, input_min, conversation_min, fluency_min)"
        " VALUES (?,?,?,?,?)",
        (local_date(conn).isoformat(), body.srs_min,
         body.input_min, body.conversation_min, body.fluency_min))
    conn.commit()
    return {"ok": True}


@router.post("/session/retell")
async def session_retell(request: Request):
    conn = request.app.state.conn
    retell = conn.execute("SELECT id FROM conversation_tasks WHERE title=?",
                          (RETELL_TITLE,)).fetchone()
    cur = conn.execute("INSERT INTO attempts(task_id, started_at) VALUES (?,?)",
                       (retell["id"], datetime.now(timezone.utc).isoformat()))
    conn.commit()
    return {"attempt_id": cur.lastrowid}


@router.post("/session/input")
async def session_input(request: Request, body: VocabSelection | None = None):
    conn = request.app.state.conn
    words, topic = [], ""
    if body:
        topic = _visible_task(conn, body.task_id)["title"]
        try:
            words = vocab_lessons.lesson_words(conn, LESSONS[topic], body.target_ids)
        except KeyError:
            raise HTTPException(404, "no lesson for this scenario")
        except ValueError as error:
            raise HTTPException(422, str(error))
    try:
        passage = await generate_passage(conn, request.app.state.llm, topic=topic,
                                         targets=[w["expression"] for w in words])
        if passage["text"] or not words:
            return passage
        reason = passage["reason"]
    except LLMUnavailable:
        if not words:
            raise HTTPException(503, "llm unavailable")
        reason = "the local model is unavailable"
    # A replay of the studied examples is not a generated, coverage-checked passage.
    return {"source": "examples", "text": "".join(w["example"] for w in words),
            "passes": None, "ratio": None, "reason": reason}


@router.get("/tts")
async def tts(request: Request, text: str = Query(min_length=1, max_length=500),
              speed: float = Query(1.0, ge=0.5, le=1.5), speaker: int = Query(1, ge=0)):
    try:
        path = await request.app.state.tts.synth(text, speaker=speaker, speed=speed)
    except TTSUnavailable:
        raise HTTPException(503, "voicevox unavailable")
    return FileResponse(path, media_type="audio/wav")


@router.get("/tts/speakers")
async def tts_speakers(request: Request):
    try:
        return await request.app.state.tts.speakers()
    except TTSUnavailable:
        raise HTTPException(503, "voicevox unavailable")


@router.post("/asr")
async def asr_endpoint(request: Request, audio: UploadFile = File(...)):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "input.webm"
        size = 0
        with src.open("wb") as output:
            while chunk := await audio.read(1024 * 1024):
                size += len(chunk)
                if size > request.app.state.asr_max_bytes:
                    raise HTTPException(413, "audio upload too large")
                output.write(chunk)
        if not size:
            raise HTTPException(422, "empty audio upload")
        wav = Path(td) / "out.wav"
        try:
            await run_in_threadpool(asr.to_wav16k, src, wav)
        except asr.ASRError as error:
            raise HTTPException(422, f"bad audio: {error}")
        result = await run_in_threadpool(asr.transcribe, wav)
    return result


@router.post("/attempts/{attempt_id}/metrics")
async def attempt_metrics(attempt_id: int, body: MetricsBody, request: Request):
    conn = request.app.state.conn
    if conn.execute("SELECT 1 FROM attempts WHERE id=?", (attempt_id,)).fetchone() is None:
        raise HTTPException(404, "no such attempt")
    m = aggregate_metrics(body.segments)
    conn.execute(
        "INSERT OR REPLACE INTO fluency_metrics(attempt_id, morae_per_min,"
        " mid_clause_pauses_per_min, mean_pause_ms, self_repairs, filled_pauses,"
        " speaking_time_s) VALUES (?,?,?,?,?,?,?)",
        (attempt_id, m["morae_per_min"], m["mid_clause_pauses_per_min"],
         m["mean_pause_ms"], m["self_repairs"], m["filled_pauses"],
         m["speaking_time_s"]))
    conn.commit()
    return m


@router.post("/attempts/{attempt_id}/grade")
async def attempt_grade(attempt_id: int, request: Request):
    try:
        result = await grade_attempt(request.app.state.conn, attempt_id,
                                     request.app.state.llm)
        for e in result["errors"]:
            e["learner_romaji"] = romanize(e["learner_form"])
            e["corrected_romaji"] = romanize(e["corrected_form"])
            e["note_romaji"] = romanize(e["note"]) if e.get("note") else None
        return result
    except KeyError:
        raise HTTPException(404, "no such attempt")
    except LLMUnavailable:
        raise HTTPException(503, "llm unavailable")


@router.post("/errors/accept")
async def errors_accept(body: AcceptBody, request: Request):
    try:
        accept_error(request.app.state.conn, body.error_id)
    except KeyError:
        raise HTTPException(404, "no such error record")
    return {"ok": True}
