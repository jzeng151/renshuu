import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from app.db import connect, init_db, DEFAULT_DB
from app.api.outcomes import router as outcomes_router
from app.api.routes import router
from app.engine.scenarios import seed_scenarios, seed_retell_task
from app.engine.grammar_seed import seed_grammar
from app.engine.lesson_content import LESSONS
from app.engine.vocab_lessons import seed_words
from app.speech.llm import LLMClient
from app.speech.tts import TTSClient


class _BodyTooLarge(Exception):
    pass


class ASRGuardMiddleware:
    def __init__(self, app, max_bytes, max_concurrent):
        self.app = app
        self.max_bytes = max_bytes
        self.max_concurrent = max_concurrent
        # ponytail: per-process cap; use a shared limiter if deployment adds workers.
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/asr":
            return await self.app(scope, receive, send)
        if self.active >= self.max_concurrent:
            return await JSONResponse({"detail": "speech recognition busy"}, 503)(
                scope, receive, send)
        self.active += 1
        try:
            headers = dict(scope.get("headers", []))
            try:
                content_length = int(headers.get(b"content-length", b"0"))
            except ValueError:
                return await JSONResponse({"detail": "invalid content-length"}, 400)(
                    scope, receive, send)
            if content_length > self.max_bytes:
                return await JSONResponse({"detail": "request body too large"}, 413)(
                    scope, receive, send)
            received = 0

            async def limited_receive():
                nonlocal received
                message = await receive()
                if message["type"] == "http.request":
                    received += len(message.get("body", b""))
                    if received > self.max_bytes:
                        raise _BodyTooLarge
                return message

            try:
                await self.app(scope, limited_receive, send)
            except _BodyTooLarge:
                await JSONResponse({"detail": "request body too large"}, 413)(
                    scope, receive, send)
        finally:
            self.active -= 1


def create_app(llm=None, tts=None):
    asr_max_bytes = int(os.environ.get("ASR_MAX_BYTES", 25 * 1024 * 1024))
    asr_max_body_bytes = int(os.environ.get("ASR_MAX_BODY_BYTES", asr_max_bytes + 1024 * 1024))
    asr_concurrency = int(os.environ.get("ASR_MAX_CONCURRENT", 1))
    if min(asr_max_bytes, asr_max_body_bytes, asr_concurrency) <= 0:
        raise ValueError("ASR limits must be positive")
    if asr_max_body_bytes <= asr_max_bytes:
        raise ValueError("ASR_MAX_BODY_BYTES must exceed ASR_MAX_BYTES")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        conn = connect(os.environ.get("APP_DB", DEFAULT_DB))
        init_db(conn)
        seed_scenarios(conn)
        seed_retell_task(conn)
        seed_grammar(conn)
        # Extend an imported deck in place. Leave uninitialized databases empty
        # so missing source data is not mistaken for a successful ingest.
        if conn.execute("SELECT 1 FROM vocab_items LIMIT 1").fetchone():
            seed_words(conn, LESSONS.values())
        app.state.conn = conn
        app.state.llm = llm or LLMClient()
        app.state.tts = tts or TTSClient()
        app.state.asr_max_bytes = asr_max_bytes
        # abandoned conversations (never /finish-ed) leak ~1MB each for the
        # process lifetime; acceptable single-user with --reload restarts
        app.state.conversations = {}
        yield
        await app.state.llm.aclose()
        await app.state.tts.aclose()
        conn.close()

    app = FastAPI(lifespan=lifespan)
    app.add_middleware(ASRGuardMiddleware, max_bytes=asr_max_body_bytes,
                       max_concurrent=asr_concurrency)
    app.add_middleware(CORSMiddleware,
                       allow_origins=["http://localhost:5173"],
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(router)
    app.include_router(outcomes_router)
    return app


app = create_app()
