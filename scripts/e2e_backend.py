"""Start a seeded test backend without touching the learner's database.

Playwright force-kills process trees on Windows. A per-run file lease lets the
next run clean up abandoned databases without deleting a concurrent run's data.
"""
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def acquire(path, *, wait=False):
    try:
        handle = path.open("a+b")
    except OSError:
        # A locked/inaccessible lease is never evidence that a run is stale.
        return None
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    deadline = time.monotonic() + (10 if wait else 0)
    while True:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            if time.monotonic() >= deadline:
                handle.close()
                return None
            time.sleep(0.1)


@contextmanager
def manager_lock(root):
    handle = acquire(root / ".lock", wait=True)
    if handle is None:
        raise RuntimeError("Another test backend is managing its temporary database; try again.")
    try:
        yield
    finally:
        handle.close()


def remove_run(root, run):
    # Only remove directories created in this tool's dedicated temp directory.
    if run.is_symlink() or run.resolve().parent != root.resolve() or not run.name.startswith("run-"):
        raise RuntimeError(f"Refusing to clean an unexpected test directory: {run}")
    try:
        shutil.rmtree(run)
    except OSError as error:
        print(f"Could not clean {run}; a later test run will retry: {error}", file=sys.stderr)


@contextmanager
def isolated_database():
    root = Path(tempfile.gettempdir()) / "renshuu-e2e"
    root.mkdir(exist_ok=True)
    with manager_lock(root):
        for previous in root.glob("run-*"):
            if previous.is_symlink() or not previous.is_dir():
                continue
            lease = acquire(previous / ".lease")
            if lease is not None:
                lease.close()
                remove_run(root, previous)
        run = Path(tempfile.mkdtemp(prefix="run-", dir=root))
        lease = acquire(run / ".lease")
        if lease is None:
            raise RuntimeError("Could not lock the test database directory.")
    try:
        yield run / "e2e.db"
    finally:
        lease.close()
        with manager_lock(root):
            if run.exists():
                remove_run(root, run)


def main():
    import uvicorn
    from app.db import connect, init_db
    from app.ingest.run import run_ingest

    with isolated_database() as database:
        # Always override APP_DB, including any real database in .env.local.
        os.environ["APP_DB"] = str(database)
        connection = connect(database)
        try:
            init_db(connection)
            run_ingest(connection, ROOT / "data" / "sources")
        finally:
            connection.close()
        print(f"E2E database: {database}", flush=True)
        uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ.get("E2E_PORT", "8711")))


if __name__ == "__main__":
    main()
