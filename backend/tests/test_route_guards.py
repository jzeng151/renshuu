import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import routes
from app.db import connect, init_db
from app.engine import settings as engine_settings
from app.engine.settings import local_date, set_setting, week_start_utc


class Upload:
    def __init__(self, body, filename):
        self.body = body
        self.filename = filename

    async def read(self, size):
        chunk, self.body = self.body[:size], self.body[size:]
        return chunk


def request(max_bytes=1024):
    state = SimpleNamespace(asr_max_bytes=max_bytes)
    return SimpleNamespace(app=SimpleNamespace(state=state))


@pytest.mark.anyio
async def test_asr_ignores_traversal_filename(tmp_path, monkeypatch):
    escaped = tmp_path / "escaped.webm"
    seen = {}

    def convert(src, dst):
        seen["src"] = src
        dst.write_bytes(b"RIFF")

    async def inline(func, *args):
        return func(*args)

    monkeypatch.setattr(routes, "run_in_threadpool", inline)
    monkeypatch.setattr(routes.asr, "to_wav16k", convert)
    monkeypatch.setattr(routes.asr, "transcribe", lambda path: {"text": "ok"})
    upload = Upload(b"audio", str(escaped))
    assert await routes.asr_endpoint(request(), upload) == {"text": "ok"}
    assert seen["src"].name == "input.webm" and not escaped.exists()


@pytest.mark.anyio
async def test_asr_rejects_oversize_before_conversion(monkeypatch):
    called = False

    def convert(src, dst):
        nonlocal called
        called = True

    monkeypatch.setattr(routes.asr, "to_wav16k", convert)
    upload = Upload(b"four", "safe.webm")
    with pytest.raises(HTTPException) as error:
        await routes.asr_endpoint(request(max_bytes=3), upload)
    assert error.value.status_code == 413 and not called


def test_local_dates_and_dst_week_boundary(tmp_path):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    set_setting(conn, "timezone", "America/New_York")
    sunday_night = datetime(2026, 8, 3, 2, tzinfo=timezone.utc)
    assert local_date(conn, sunday_night).isoformat() == "2026-08-02"
    after_spring_dst = datetime(2026, 3, 9, 12, tzinfo=timezone.utc)
    assert week_start_utc(conn, after_spring_dst).isoformat() == "2026-03-09T04:00:00+00:00"


def test_asr_body_middleware_limits_chunked_requests():
    from app.main import ASRGuardMiddleware

    entered = False

    async def draining_app(scope, receive, send):
        nonlocal entered
        entered = True
        while (await receive()).get("more_body"):
            pass

    messages = [
        {"type": "http.request", "body": b"123", "more_body": True},
        {"type": "http.request", "body": b"456", "more_body": False},
    ]
    sent = []

    async def receive():
        return messages.pop(0)

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "path": "/api/asr", "headers": []}
    asyncio.run(ASRGuardMiddleware(draining_app, 5, 1)(scope, receive, send))
    assert entered and sent[0]["status"] == 413


def test_asr_body_middleware_rejects_large_content_length_before_app():
    from app.main import ASRGuardMiddleware

    entered = False

    async def app(scope, receive, send):
        nonlocal entered
        entered = True

    sent = []

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "path": "/api/asr",
             "headers": [(b"content-length", b"6")]}
    asyncio.run(ASRGuardMiddleware(app, 5, 1)(scope, lambda: None, send))
    assert not entered and sent[0]["status"] == 413


def test_asr_middleware_rejects_concurrent_request():
    from app.main import ASRGuardMiddleware

    async def scenario():
        started = asyncio.Event()
        release = asyncio.Event()

        async def app(scope, receive, send):
            started.set()
            await release.wait()

        guard = ASRGuardMiddleware(app, 100, 1)
        scope = {"type": "http", "path": "/api/asr", "headers": []}
        first = asyncio.create_task(guard(scope, lambda: None, lambda message: None))
        await started.wait()
        sent = []

        async def send(message):
            sent.append(message)

        await guard(scope, lambda: None, send)
        release.set()
        await first
        return sent

    assert asyncio.run(scenario())[0]["status"] == 503


def test_dashboard_dates_fluency_in_user_timezone(tmp_path, monkeypatch):
    conn = connect(tmp_path / "t.db")
    init_db(conn)
    conn.execute(
        "INSERT INTO conversation_tasks(id,title,register,task_type,persona,opening,fallback_lines)"
        " VALUES (1,'t','polite','narrative','p','o','[]')")
    conn.execute("INSERT INTO attempts(id,task_id,started_at) VALUES (1,1,?)",
                 ("2026-08-03T02:00:00+00:00",))
    conn.execute(
        "INSERT INTO fluency_metrics(attempt_id,morae_per_min,mid_clause_pauses_per_min,"
        " self_repairs) VALUES (1,100,2,1)")
    conn.commit()

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 8, 3, 2, tzinfo=timezone.utc)

    monkeypatch.setattr(routes, "datetime", FixedDatetime)
    monkeypatch.setattr(engine_settings, "datetime", FixedDatetime)
    request_obj = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(conn=conn)))
    result = asyncio.run(routes.dashboard(request_obj))
    assert result["fluency"][0]["date"] == "2026-08-02"
    body = routes.SessionLogBody(srs_min=1, input_min=1, conversation_min=1, fluency_min=1)
    asyncio.run(routes.session_log(body, request_obj))
    assert conn.execute("SELECT date FROM sessions").fetchone()[0] == "2026-08-02"
