import json
import sqlite3
from datetime import UTC, datetime

import httpx
import pytest

from app.db import connect, init_db
from app.engine.fsrs_scheduler import due_items, review_item
from app.engine.grader import GRADER_SCHEMA, VALID_TYPES, accept_error, grade_attempt
from app.engine.scenarios import seed_scenarios
from app.engine.settings import set_setting
from app.speech.llm import LLMClient, LLMUnavailable

GRADE_JSON = json.dumps({
    "errors": [
        {"type": "lexical", "learner_form": "見れました",
         "corrected_form": "見られました", "note": "ら抜き"},
        {"type": "register", "learner_form": "うん",
         "corrected_form": "はい", "note": "丁寧語の場面"}
    ],
    "register_ok": False
}, ensure_ascii=False)


def make_conn(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_scenarios(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                 " VALUES ('見る','みる','to see',5)")
    conn.execute(
        "INSERT INTO attempts(task_id, started_at, transcript_json) VALUES (3, 't', ?)",
        (json.dumps([{"role": "assistant", "content": "いらっしゃいませ"},
                     {"role": "user", "content": "映画を見れました。うん"}],
                    ensure_ascii=False),))
    conn.commit()
    return conn


def llm_json(payload):
    def handler(request):
        return httpx.Response(200, json={"message": {"content": payload}})
    return LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))


@pytest.mark.anyio
async def test_grade_requests_grader_schema(tmp_path):
    conn = make_conn(tmp_path)
    sent = []

    def handler(request):
        sent.append(json.loads(request.content)["format"])
        return httpx.Response(200, json={"message": {"content": GRADE_JSON}})
    llm = LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))
    await grade_attempt(conn, attempt_id=1, llm=llm)
    assert sent == [GRADER_SCHEMA]
    schema = sent[0]
    assert set(schema["required"]) == {"errors", "register_ok"}
    correction = schema["properties"]["errors"]["items"]
    assert set(correction["required"]) == {"type", "learner_form", "corrected_form", "note"}
    assert set(correction["properties"]["type"]["enum"]) == VALID_TYPES


@pytest.mark.anyio
async def test_grade_attempt_stores_errors(tmp_path):
    conn = make_conn(tmp_path)
    result = await grade_attempt(conn, attempt_id=1, llm=llm_json(GRADE_JSON))
    assert len(result["errors"]) == 2
    rows = conn.execute("SELECT * FROM error_records WHERE attempt_id=1").fetchall()
    assert {r["error_type"] for r in rows} == {"lexical", "register"}
    lex = next(r for r in rows if r["error_type"] == "lexical")
    assert lex["vocab_item_id"] is None
    assert result["errors"][0]["vocab_item_id"] is None


@pytest.mark.anyio
@pytest.mark.parametrize('payload', [
    {"errors": "garbage", "register_ok": True},
    {"errors": [], "register_ok": "false"},
    {"errors": []},
    {"errors": [json.loads(GRADE_JSON)['errors'][0], {"type": "grammar"}], "register_ok": True},
])
async def test_malformed_grades_are_not_clean_grades_or_partial_writes(tmp_path, payload):
    conn = make_conn(tmp_path)
    with pytest.raises(LLMUnavailable):
        await grade_attempt(conn, attempt_id=1, llm=llm_json(json.dumps(payload)))
    assert conn.execute('SELECT COUNT(*) FROM error_records').fetchone()[0] == 0


@pytest.mark.anyio
@pytest.mark.parametrize('field,value', [
    ('learner_form', '\ud800'), ('corrected_form', '\udfff'), ('note', '\ud800'), ('note', '　 '),
])
async def test_invalid_second_correction_cannot_leak_into_a_later_save(tmp_path, field, value):
    conn = make_conn(tmp_path)
    grade = json.loads(GRADE_JSON)
    grade['errors'][1][field] = value
    with pytest.raises(LLMUnavailable):
        await grade_attempt(conn, 1, llm_json(json.dumps(grade)))
    set_setting(conn, 'tts_speed', 0.75)
    conn.close()
    reopened = connect(tmp_path / 't.db')
    try:
        assert reopened.execute('SELECT COUNT(*) FROM error_records').fetchone()[0] == 0
    finally:
        reopened.close()


@pytest.mark.anyio
async def test_model_cannot_set_client_state_on_a_correction(tmp_path):
    conn = make_conn(tmp_path)
    grade = json.loads(GRADE_JSON)
    grade['errors'][0].update(accepted=True, revealed=True, id=999)
    result = await grade_attempt(conn, 1, llm_json(json.dumps(grade)))
    first = result['errors'][0]
    assert 'accepted' not in first and 'revealed' not in first
    assert first['id'] == conn.execute('SELECT id FROM error_records ORDER BY id').fetchone()[0]
    assert due_items(conn) == []
    conn.close()


@pytest.mark.anyio
async def test_failed_second_insert_rolls_back_the_batch(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute("""CREATE TEMP TRIGGER reject_register BEFORE INSERT ON error_records
                    WHEN NEW.error_type='register'
                    BEGIN SELECT RAISE(ABORT, 'insert failed'); END""")
    with pytest.raises(sqlite3.IntegrityError, match='insert failed'):
        await grade_attempt(conn, 1, llm_json(GRADE_JSON))
    set_setting(conn, 'tts_speed', 0.75)
    assert conn.execute('SELECT COUNT(*) FROM error_records').fetchone()[0] == 0
    conn.close()


@pytest.mark.anyio
async def test_valid_grade_can_report_no_corrections(tmp_path):
    grade = {"errors": [], "register_ok": True}
    assert await grade_attempt(make_conn(tmp_path), 1, llm_json(json.dumps(grade))) == grade


@pytest.mark.anyio
async def test_grade_empty_transcript_skips_llm(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO attempts(task_id, started_at, transcript_json) VALUES (3, 't', ?)",
        (json.dumps([{"role": "assistant", "content": "いらっしゃいませ"}],
                    ensure_ascii=False),))
    conn.commit()
    def handler(request):
        raise AssertionError("llm must not be called for an empty transcript")
    llm = LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))
    result = await grade_attempt(conn, attempt_id=2, llm=llm)
    assert result == {"errors": [], "register_ok": True}
    assert conn.execute("SELECT COUNT(*) FROM error_records").fetchone()[0] == 0


@pytest.mark.parametrize("error_type,learner,corrected,old_vocab_id", [
    ("lexical", "海で写真を作りました", "海で写真を撮りました", None),
    ("lexical", "見れました", "見られました", 1),
    ("grammar", "駅に会います", "駅で会います", None),
    ("register", "うん", "はい", None),
], ids=["lexical", "legacy-match", "grammar", "register"])
def test_accept_error_schedules_only_the_correction_immediately(
        tmp_path, error_type, learner, corrected, old_vocab_id):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO error_records(id, attempt_id, error_type, learner_form, corrected_form, vocab_item_id)"
        " VALUES (7, 1, ?, ?, ?, ?)", (error_type, learner, corrected, old_vocab_id))
    conn.commit()
    accept_error(conn, error_id=7)
    assert [(r["item_type"], r["item_id"], r["direction"]) for r in due_items(conn)] == [
        ("correction", "7", "production")]
    assert len(due_items(conn, now=datetime.max.replace(tzinfo=UTC))) == 1
    assert conn.execute("SELECT accepted FROM error_records WHERE id=7").fetchone()[0] == 1


@pytest.mark.anyio
async def test_reaccept_after_answer_preserves_schedule(tmp_path):
    conn = make_conn(tmp_path)
    result = await grade_attempt(conn, attempt_id=1, llm=llm_json(GRADE_JSON))
    error_id = result["errors"][0]["id"]
    accept_error(conn, error_id)
    [card] = due_items(conn)
    answer = review_item(conn, card["item_type"], card["item_id"], card["direction"], rating=4)
    accept_error(conn, error_id)
    assert due_items(conn) == []
    [scheduled] = due_items(conn, now=datetime.max.replace(tzinfo=UTC))
    assert scheduled["due"] == answer["due"]
    assert scheduled["state"] == answer["state"]


def test_startup_and_replay_leave_previously_accepted_history_alone(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO error_records(attempt_id, error_type, learner_form, corrected_form,"
        " vocab_item_id, accepted) VALUES (1, 'lexical', '見れました', '見られました', 1, 1)")
    old = review_item(conn, "vocab", "1", "production", rating=1)
    init_db(conn)
    accept_error(conn, error_id=1)
    [card] = due_items(conn, now=datetime.max.replace(tzinfo=UTC))
    assert (card["item_type"], card["item_id"], card["due"]) == ("vocab", "1", old["due"])


def test_card_write_failure_leaves_error_unaccepted_and_retryable(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO error_records(attempt_id, error_type, learner_form, corrected_form)"
        " VALUES (1, 'register', 'うん', 'はい')")
    conn.commit()
    conn.execute("""CREATE TEMP TRIGGER reject_card AFTER INSERT ON knowledge_state
                    BEGIN SELECT RAISE(ABORT, 'card failed'); END""")
    with pytest.raises(sqlite3.IntegrityError, match="card failed"):
        accept_error(conn, error_id=1)
    assert conn.execute("SELECT accepted FROM error_records WHERE id=1").fetchone()[0] == 0
    assert due_items(conn) == []
    conn.execute("DROP TRIGGER reject_card")
    accept_error(conn, error_id=1)
    assert len(due_items(conn)) == 1
