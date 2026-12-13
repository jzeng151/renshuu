from types import SimpleNamespace
import httpx
import pytest
from app.db import connect, init_db
from app.engine.input_gen import generate_passage
from app.speech.llm import LLMClient


@pytest.fixture()
def conn():
    c = connect(":memory:")
    init_db(c)
    yield c
    c.close()


def _seed_known(conn, words):
    for i, (expr, reading) in enumerate(words, start=1):
        conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level)"
                     " VALUES (?,?,?,5)", (expr, reading, "m"))
        conn.execute(
            "INSERT INTO knowledge_state(item_type,item_id,direction,card_json,due,state,stability)"
            " VALUES ('vocab',?,'recognition','{}','2026-01-01T00:00:00+00:00','Review',30)",
            (str(i),))
    conn.commit()


def _llm(replies):
    it = iter(replies)
    def handler(request):
        return httpx.Response(200, json={"message": {"content": next(it)}})
    return LLMClient(base_url="http://test", transport=httpx.MockTransport(handler))


WORDS = [("私", "わたし"), ("水", "みず"), ("飲む", "のむ"), ("毎日", "まいにち"),
         ("好き", "すき")]


@pytest.mark.anyio
async def test_small_known_set_refuses(conn, anyio_backend):
    r = await generate_passage(conn, _llm(["x"]), min_known=50)
    assert r["text"] is None and r["passes"] is False


@pytest.mark.anyio
async def test_passing_passage_returned(conn, anyio_backend):
    _seed_known(conn, WORDS)
    r = await generate_passage(conn, _llm(["私は毎日水を飲む。"]), min_known=3)
    assert r["passes"] is True
    assert "水" in r["text"]


@pytest.mark.anyio
async def test_retries_then_best_effort(conn, anyio_backend, caplog):
    _seed_known(conn, WORDS)
    # three failing candidates: returns the last one flagged passes=False
    bad = "量子力学は難解な学問体系である。"
    r = await generate_passage(conn, _llm([bad, bad, bad]), min_known=3)
    assert r["passes"] is False and r["text"] == bad
    assert 'Input retries exhausted' in caplog.text and bad not in caplog.text


@pytest.mark.anyio
async def test_lesson_targets_are_required_and_allowed_only_for_this_passage(conn):
    _seed_known(conn, WORDS)
    prompts = []
    replies = iter(["水を飲みます。", "コンビニで水を飲みます。"])

    async def chat(messages):
        prompts.append(messages[-1]["content"])
        return next(replies)

    r = await generate_passage(conn, SimpleNamespace(chat=chat), min_known=3,
                               targets=["コンビニ"], topic="買い物")
    assert r["passes"] and r["text"] == "コンビニで水を飲みます。"
    assert len(prompts) == 2 and all("コンビニ" in p and "買い物" in p for p in prompts)
    plain = await generate_passage(conn, _llm([r["text"]] * 3), min_known=3)
    assert not plain["passes"]
