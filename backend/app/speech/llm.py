import json
import os

import httpx

DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:32b")
DEFAULT_BASE = os.environ.get("OLLAMA_URL", "http://localhost:11434")
TIMEOUT_S = 30.0


class LLMUnavailable(Exception):
    pass


class LLMClient:
    def __init__(self, base_url=DEFAULT_BASE, model=DEFAULT_MODEL, transport=None,
                 timeout=TIMEOUT_S):
        self.model = model
        self._http = httpx.AsyncClient(
            base_url=base_url, timeout=timeout, transport=transport)

    async def _post(self, payload):
        try:
            r = await self._http.post("/api/chat", json=payload)
            r.raise_for_status()
            reply = r.json()
            if (not isinstance(reply, dict) or reply.get("error") is not None
                    or reply.get("done", True) is not True
                    or reply.get("done_reason", "stop") != "stop"):
                raise LLMUnavailable("Incomplete model reply")
            content = reply["message"]["content"]
            if not isinstance(content, str):
                raise LLMUnavailable("Model reply was not text")
            return content
        except (httpx.TransportError, httpx.HTTPStatusError,
                ValueError, RecursionError, KeyError, TypeError) as e:
            raise LLMUnavailable(str(e)) from e

    async def chat(self, messages, temperature=0.7):
        return await self._post({
            "model": self.model, "messages": messages, "stream": False,
            "think": False, "options": {"temperature": temperature}})

    async def chat_json(self, messages, schema=None):
        content = await self._post({
            "model": self.model, "messages": messages, "stream": False,
            "think": False, "format": schema if schema is not None else "json",
            "options": {"temperature": 0}})
        try:
            return json.loads(content)
        except (ValueError, RecursionError) as e:
            raise LLMUnavailable(f"model returned invalid json: {e}")

    async def aclose(self):
        await self._http.aclose()
