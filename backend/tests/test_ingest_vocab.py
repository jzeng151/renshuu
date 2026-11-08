from pathlib import Path
from app.db import connect, init_db
from app.ingest.vocab import ingest_vocab_file

FIX = Path(__file__).parent / "fixtures"


def test_ingest_dedupes_by_expression_reading(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    n = ingest_vocab_file(conn, FIX / "vocab_n5.csv", level=5)
    assert n == 2
    rows = conn.execute("SELECT expression, jlpt_level FROM vocab_items ORDER BY id").fetchall()
    assert [r["expression"] for r in rows] == ["会う", "青い"]
    assert rows[0]["jlpt_level"] == 5


def test_cross_level_dedup_and_homograph_retention(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    ingest_vocab_file(conn, FIX / "vocab_n5.csv", level=5)
    n = ingest_vocab_file(conn, FIX / "vocab_n4.csv", level=4)
    assert n == 2  # 会う/あう suppressed cross-level; the two 上 homographs insert
    au = conn.execute(
        "SELECT jlpt_level FROM vocab_items WHERE expression='会う'").fetchall()
    assert [r["jlpt_level"] for r in au] == [5]
    ue = conn.execute(
        "SELECT reading, jlpt_level FROM vocab_items WHERE expression='上' ORDER BY reading").fetchall()
    assert [(r["reading"], r["jlpt_level"]) for r in ue] == [("うえ", 4), ("じょう", 4)]
