import json

import httpx
import pytest

from app.speech.llm import LLMClient, LLMUnavailable


def make_client(handler):
    transport = httpx.MockTransport(handler)
    return LLMClient(base_url="http://test", model="qwen3:32b", transport=transport)


@pytest.mark.anyio
async def test_chat_returns_content():
    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == "qwen3:32b"
        assert body["stream"] is False
        assert body["think"] is False
        return httpx.Response(200, json={"message": {"content": "こんにちは"}})
    client = make_client(handler)
    out = await client.chat([{"role": "user", "content": "hi"}])
    assert out == "こんにちは"


@pytest.mark.anyio
async def test_chat_json_mode_parses():
    def handler(request):
        body = json.loads(request.content)
        assert body["format"] == "json"
        assert body["options"]["temperature"] == 0
        return httpx.Response(200, json={"message": {"content": '{"ok": true}'}})
    client = make_client(handler)
    out = await client.chat_json([{"role": "user", "content": "grade"}])
    assert out == {"ok": True}


@pytest.mark.anyio
@pytest.mark.parametrize('status', [
    {"done": False}, {"done": "false"}, {"done": True, "done_reason": "length"},
    {"error": "model stopped"},
])
async def test_incomplete_reply_cannot_be_a_clean_grade(status):
    def handler(request):
        return httpx.Response(200, json={**status, "message": {
            "content": '{"errors": [], "register_ok": true}'}})

    with pytest.raises(LLMUnavailable):
        await make_client(handler).chat_json([{"role": "user", "content": "grade"}])


@pytest.mark.anyio
async def test_invalid_response_encoding_is_unavailable():
    def handler(request):
        return httpx.Response(200, content=b'{"message":{"content":"\xff"}}')

    with pytest.raises(LLMUnavailable):
        await make_client(handler).chat_json([])


@pytest.mark.anyio
async def test_chat_json_sends_schema_as_format():
    schema = {"type": "object", "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}

    def handler(request):
        assert json.loads(request.content)["format"] == schema
        return httpx.Response(200, json={"message": {"content": '{"ok": false}'}})
    client = make_client(handler)
    out = await client.chat_json([{"role": "user", "content": "grade"}], schema=schema)
    assert out == {"ok": False}


@pytest.mark.anyio
async def test_connection_error_raises_unavailable():
    def handler(request):
        raise httpx.ConnectError("refused")
    client = make_client(handler)
    with pytest.raises(LLMUnavailable):
        await client.chat([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_chat_json_invalid_payload_raises_unavailable():
    def handler(request):
        return httpx.Response(200, json={"message": {"content": "not json"}})
    client = make_client(handler)
    with pytest.raises(LLMUnavailable):
        await client.chat_json([{"role": "user", "content": "grade"}])


@pytest.mark.anyio
@pytest.mark.parametrize('envelope', [{"unexpected": True}, {"message": {"content": None}}])
async def test_malformed_envelope_raises_unavailable(envelope):
    def handler(request):
        return httpx.Response(200, json=envelope)
    client = make_client(handler)
    with pytest.raises(LLMUnavailable):
        await client.chat([{"role": "user", "content": "hi"}])
