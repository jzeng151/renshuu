import json
import httpx
import pytest
from app.db import connect, init_db
from app.engine.scenarios import seed_scenarios
from app.engine.grader import grade_attempt, accept_error, GRADER_SCHEMA, VALID_TYPES
from app.speech.llm import LLMClient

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
    assert GRADER_SCHEMA["required"] == ["errors", "register_ok"]
    assert set(GRADER_SCHEMA["properties"]["errors"]["items"]["properties"]["type"]["enum"]) == VALID_TYPES


@pytest.mark.anyio
async def test_grade_attempt_stores_errors(tmp_path):
    conn = make_conn(tmp_path)
    result = await grade_attempt(conn, attempt_id=1, llm=llm_json(GRADE_JSON))
    assert len(result["errors"]) == 2
    rows = conn.execute("SELECT * FROM error_records WHERE attempt_id=1").fetchall()
    assert {r["error_type"] for r in rows} == {"lexical", "register"}
    lex = next(r for r in rows if r["error_type"] == "lexical")
    assert lex["vocab_item_id"] == 1  # matched 見る via lemma


@pytest.mark.anyio
async def test_grade_malformed_json_returns_empty(tmp_path):
    conn = make_conn(tmp_path)
    result = await grade_attempt(conn, attempt_id=1, llm=llm_json('{"errors": "garbage"}'))
    assert result["errors"] == []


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


def test_accept_error_resets_production_card(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO error_records(attempt_id, error_type, learner_form, corrected_form, vocab_item_id)"
        " VALUES (1, 'lexical', '見れました', '見られました', 1)")
    conn.commit()
    accept_error(conn, error_id=1)
    row = conn.execute(
        "SELECT * FROM knowledge_state WHERE item_type='vocab' AND item_id='1'"
        " AND direction='production'").fetchone()
    assert row is not None
    assert conn.execute("SELECT accepted FROM error_records WHERE id=1").fetchone()[0] == 1


def test_accept_error_twice_does_not_repenalize(tmp_path):
    conn = make_conn(tmp_path)
    conn.execute(
        "INSERT INTO error_records(attempt_id, error_type, learner_form, corrected_form, vocab_item_id)"
        " VALUES (1, 'lexical', '見れました', '見られました', 1)")
    conn.commit()
    accept_error(conn, error_id=1)
    before = conn.execute(
        "SELECT card_json, due FROM knowledge_state WHERE item_type='vocab'"
        " AND item_id='1' AND direction='production'").fetchone()
    accept_error(conn, error_id=1)
    after = conn.execute(
        "SELECT card_json, due FROM knowledge_state WHERE item_type='vocab'"
        " AND item_id='1' AND direction='production'").fetchone()
    assert (after["card_json"], after["due"]) == (before["card_json"], before["due"])
    assert conn.execute("SELECT accepted FROM error_records WHERE id=1").fetchone()[0] == 1
