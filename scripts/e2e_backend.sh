#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export APP_DB="${APP_DB:-$(mktemp -d)/e2e.db}"
cd "$ROOT/backend"
E2E_ROOT="$ROOT" .venv/bin/python - <<'PY'
import os
from pathlib import Path
from app.db import connect, init_db
from app.ingest.run import run_ingest
conn = connect(os.environ["APP_DB"])
init_db(conn)
run_ingest(conn, Path(os.environ["E2E_ROOT"]) / "data" / "sources")
conn.close()
PY
exec .venv/bin/uvicorn app.main:app --port "${E2E_PORT:-8710}"
