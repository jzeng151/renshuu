import os
import sys
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def test_server():
    from app.engine.lesson_content import LESSONS
    from app.engine.vocab_lessons import seed_words
    from app.ingest.run import run_ingest
    from app.main import create_app

    os.environ['APP_DB'] = ':memory:'
    template = create_app()
    learners = {}

    @asynccontextmanager
    async def lifespan(server):
        async with template.router.lifespan_context(template):
            run_ingest(template.state.conn, ROOT / 'data' / 'sources')
            seed_words(template.state.conn, LESSONS.values())
            try:
                yield
            finally:
                for _, stack in learners.values():
                    await stack.aclose()

    server = FastAPI(lifespan=lifespan)

    @server.get('/api/e2e/ready')
    async def ready():
        return True

    @server.post('/api/e2e/learner')
    async def start(response: Response):
        key = uuid4().hex
        app = create_app()
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(app.router.lifespan_context(app))
            template.state.conn.backup(app.state.conn)
            learners[key] = app, stack.pop_all()
        response.set_cookie('learner', key, httponly=True, samesite='strict')

    @server.delete('/api/e2e/learner')
    async def finish(request: Request, response: Response):
        session = learners.pop(request.cookies.get('learner'), None)
        if session:
            await session[1].aclose()
        response.delete_cookie('learner')

    @server.get('/api/e2e/vocab-id')
    async def vocab_id(expression: str, reading: str):
        row = template.state.conn.execute(
            'SELECT id FROM vocab_items WHERE expression=? AND reading=?', (expression, reading)).fetchone()
        if row is None:
            raise HTTPException(404, 'Missing vocabulary fixture')
        return row[0]

    async def forward(scope, receive, send):
        session = learners.get(Request(scope).cookies.get('learner'))
        if not session:
            raise HTTPException(409, 'Start an isolated test learner first')
        await session[0](scope, receive, send)

    server.mount('/', forward)
    return server


if __name__ == "__main__":
    uvicorn.run(test_server(), host='127.0.0.1', port=int(os.environ.get('E2E_PORT', '8711')))
