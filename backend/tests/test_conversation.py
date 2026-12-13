import json

import httpx
import pytest

from app.db import connect, init_db
from app.engine.conversation import Conversation
from app.engine.scenarios import SCENARIOS, seed_scenarios
from app.speech.llm import LLMClient


def make_conn(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    seed_scenarios(conn)
    return conn


def seed_known(conn, words):
    for i, expr in enumerate(words, start=1):
        conn.execute(
            "INSERT INTO vocab_items(expression,reading,meaning,jlpt_level) VALUES (?,?,?,3)",
            (expr, "x", "m"))
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',30)",
            (str(i),))
    conn.commit()


def llm_returning(*replies):
    replies = list(replies)
    def handler(request):
        return httpx.Response(200, json={"message": {"content": replies.pop(0)}})
    return LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))


def test_seed_scenarios_idempotent(tmp_path):
    conn = make_conn(tmp_path)
    seed_scenarios(conn)
    n = conn.execute("SELECT COUNT(*) FROM conversation_tasks").fetchone()[0]
    assert n == len(SCENARIOS)


@pytest.mark.anyio
async def test_turn_accepts_covered_reply(tmp_path):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る", "今日", "好き"])
    convo = Conversation(conn, task_id=1, llm=llm_returning("映画が好き？"))
    reply = await convo.turn("今日映画を見た")
    assert reply["text"] == "映画が好き？"
    assert reply["fallback"] is False
    row = conn.execute("SELECT transcript_json FROM attempts WHERE id=?",
                       (convo.attempt_id,)).fetchone()
    transcript = json.loads(row["transcript_json"])
    assert [m["role"] for m in transcript] == ["assistant", "user", "assistant"]


@pytest.mark.anyio
async def test_turn_retries_then_falls_back(tmp_path, caplog):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る"])
    hard = "その監督の演出は前衛的で素晴らしいですね"
    convo = Conversation(conn, task_id=1, llm=llm_returning(hard, hard, hard))
    reply = await convo.turn("映画を見た")
    assert reply["fallback"] is True
    fallbacks = json.loads(conn.execute(
        "SELECT fallback_lines FROM conversation_tasks WHERE id=1").fetchone()["fallback_lines"])
    assert reply["text"] in fallbacks
    assert 'Conversation retries exhausted' in caplog.text and hard not in caplog.text


@pytest.mark.anyio
async def test_llm_unavailable_falls_back_immediately(tmp_path):
    conn = make_conn(tmp_path)
    def handler(request):
        raise httpx.ConnectError("down")
    llm = LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))
    convo = Conversation(conn, task_id=1, llm=llm)
    reply = await convo.turn("こんにちは")
    assert reply["fallback"] is True


@pytest.mark.anyio
@pytest.mark.parametrize('split_bill', [False, True])
async def test_offline_restaurant_supports_the_card_payment_goal(tmp_path, split_bill):
    conn = make_conn(tmp_path)
    task_id = conn.execute("SELECT id FROM conversation_tasks WHERE title='レストランで注文する'").fetchone()[0]

    def offline(request):
        raise httpx.ConnectError('offline')

    llm = LLMClient(base_url='http://test', transport=httpx.MockTransport(offline))
    convo = Conversation(conn, task_id, llm)
    for line in ('今日のおすすめは何ですか。', '焼き魚定食をお願いします。',
                 'ご飯は少なめにしてください。', 'お会計をお願いします。'):
        assert (await convo.turn(line))['fallback']
    if split_bill:
        split = await convo.turn('別々に払ってもいいですか。')
        assert '別々' in split['text'] and 'カード' not in split['text']
        convo = Conversation.resume(conn, convo.attempt_id, llm)
    reply = await convo.turn('クレジットカードは使えますか。')
    assert 'カード' in reply['text'] and '別々' not in reply['text']


@pytest.mark.anyio
async def test_think_blocks_stripped(tmp_path):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る", "好き"])
    convo = Conversation(conn, task_id=1,
                         llm=llm_returning("<think>english reasoning here</think>映画が好き？"))
    reply = await convo.turn("映画を見た")
    assert reply["text"] == "映画が好き？" and reply["fallback"] is False


@pytest.mark.anyio
async def test_three_sentence_replies_rejected(tmp_path):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る", "好き", "今日"])
    long3 = "映画が好き？今日見る？映画を見る？"
    convo = Conversation(conn, task_id=1, llm=llm_returning(long3, long3, long3))
    reply = await convo.turn("映画")
    assert reply["fallback"] is True


def test_target_items_reach_the_prompt(tmp_path):
    conn = make_conn(tmp_path)
    convo = Conversation(conn, task_id=1, llm=llm_returning("x"),
                         target_items=["映画", "楽しい"])
    assert "映画" in convo.messages[0]["content"]
    row = conn.execute("SELECT target_item_ids FROM attempts WHERE id=?",
                       (convo.attempt_id,)).fetchone()
    assert json.loads(row["target_item_ids"]) == []


def test_target_ids_keep_the_same_prompt_after_resume(tmp_path):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る"])
    ids = dict(conn.execute("SELECT expression, id FROM vocab_items"))
    targets = [ids['見る'], ids['映画'], ids['見る']]
    convo = Conversation(conn, task_id=1, llm=llm_returning("x"), target_ids=targets)
    stored = json.loads(conn.execute(
        "SELECT target_item_ids FROM attempts WHERE id=?",
        (convo.attempt_id,)).fetchone()["target_item_ids"])
    assert stored == targets
    assert "見る、映画" in convo.messages[0]["content"]
    resumed = Conversation.resume(conn, convo.attempt_id, llm_returning("x"))
    assert resumed.messages == convo.messages


@pytest.mark.anyio
async def test_resume_rebuilds_open_attempt(tmp_path):
    conn = make_conn(tmp_path)
    seed_known(conn, ["映画", "見る", "好き"])
    convo = Conversation(conn, task_id=1, llm=llm_returning("映画が好き？"))
    await convo.turn("映画を見た")
    aid = convo.attempt_id
    resumed = Conversation.resume(conn, aid, llm_returning("x"))
    assert resumed.attempt_id == aid
    assert [m["role"] for m in resumed.messages] == [
        "system", "assistant", "user", "assistant"]
    assert resumed.messages[-1]["content"] == convo.messages[-1]["content"]
    convo.finish()
    with pytest.raises(KeyError):
        Conversation.resume(conn, aid, llm_returning("x"))
