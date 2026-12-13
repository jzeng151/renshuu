import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS vocab_items(
  id INTEGER PRIMARY KEY,
  expression TEXT NOT NULL,
  reading TEXT NOT NULL,
  meaning TEXT NOT NULL,
  jlpt_level INTEGER NOT NULL CHECK(jlpt_level BETWEEN 1 AND 5),
  freq_rank INTEGER,
  UNIQUE(expression, reading)
);
CREATE TABLE IF NOT EXISTS kanji_items(
  kanji TEXT PRIMARY KEY,
  jlpt_level INTEGER,
  strokes INTEGER,
  meanings TEXT NOT NULL,
  on_readings TEXT NOT NULL,
  kun_readings TEXT NOT NULL,
  components TEXT NOT NULL,
  topo_order INTEGER
);
CREATE TABLE IF NOT EXISTS components(
  component TEXT PRIMARY KEY,
  strokes INTEGER NOT NULL,
  taught INTEGER NOT NULL DEFAULT 0,
  meanings TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS knowledge_state(
  id INTEGER PRIMARY KEY,
  item_type TEXT NOT NULL CHECK(item_type IN ('vocab','kanji','grammar','component')),
  item_id TEXT NOT NULL,
  direction TEXT NOT NULL CHECK(direction IN ('recognition','production')),
  card_json TEXT NOT NULL,
  due TEXT NOT NULL,
  state TEXT NOT NULL,
  stability REAL NOT NULL,
  UNIQUE(item_type, item_id, direction)
);
CREATE TABLE IF NOT EXISTS placement_sessions(
  id INTEGER PRIMARY KEY,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('open','finished','inflated')),
  payload_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversation_tasks(
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  register TEXT NOT NULL CHECK(register IN ('casual','polite','keigo')),
  task_type TEXT NOT NULL CHECK(task_type IN ('info_gap','narrative','transaction')),
  persona TEXT NOT NULL,
  opening TEXT NOT NULL,
  fallback_lines TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY,
  task_id INTEGER NOT NULL REFERENCES conversation_tasks(id),
  started_at TEXT NOT NULL,
  finished_at TEXT,
  transcript_json TEXT NOT NULL DEFAULT '[]',
  target_item_ids TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS error_records(
  id INTEGER PRIMARY KEY,
  attempt_id INTEGER NOT NULL REFERENCES attempts(id),
  error_type TEXT NOT NULL CHECK(error_type IN ('lexical','grammar','register')),
  learner_form TEXT NOT NULL,
  corrected_form TEXT NOT NULL,
  note TEXT,
  vocab_item_id INTEGER,
  accepted INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS fluency_metrics(
  attempt_id INTEGER PRIMARY KEY REFERENCES attempts(id),
  morae_per_min REAL,
  mid_clause_pauses_per_min REAL,
  mean_pause_ms REAL,
  self_repairs INTEGER,
  filled_pauses INTEGER,
  speaking_time_s REAL
);
CREATE TABLE IF NOT EXISTS grammar_points(
  id INTEGER PRIMARY KEY,
  pattern TEXT NOT NULL UNIQUE,
  jlpt_level INTEGER NOT NULL CHECK(jlpt_level BETWEEN 1 AND 5),
  explanation TEXT NOT NULL,
  examples TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY,
  date TEXT NOT NULL,
  srs_min REAL NOT NULL DEFAULT 0,
  input_min REAL NOT NULL DEFAULT 0,
  conversation_min REAL NOT NULL DEFAULT 0,
  fluency_min REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS settings(
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS review_requests(
  request_id TEXT PRIMARY KEY,
  item_type TEXT NOT NULL,
  item_id TEXT NOT NULL,
  direction TEXT NOT NULL,
  rating INTEGER NOT NULL,
  result_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ks_due ON knowledge_state(due);
CREATE INDEX IF NOT EXISTS idx_vocab_reading ON vocab_items(reading);
"""

# Additive migrations for columns on tables that already exist in deployed DBs.
# ALTER TABLE ADD COLUMN raises OperationalError once applied; that is the
# "already migrated" signal, so the except is not a silent failure hole.
MIGRATIONS = [
    "ALTER TABLE conversation_tasks ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE components ADD COLUMN meanings TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE vocab_items ADD COLUMN supplemental INTEGER NOT NULL DEFAULT 0",
]


def connect(path=DEFAULT_DB):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Shared app-wide. check_same_thread=False does NOT make concurrent use safe:
    # callers must keep access single-threaded (API routes are async on one loop
    # thread) or hold their own lock. Unsynchronized writes drop data silently.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    for stmt in MIGRATIONS:
        try:
            conn.execute(stmt)
        except sqlite3.OperationalError:
            pass
    conn.commit()
