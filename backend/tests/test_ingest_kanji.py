import json
from pathlib import Path
from app.db import connect, init_db
from app.ingest.kanji import ingest_kanji

FIX = Path(__file__).parent / "fixtures"


def make_conn(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    return conn


def test_ingest_kanji_merges_sources(tmp_path):
    conn = make_conn(tmp_path)
    stats = ingest_kanji(conn, FIX)
    assert stats == {"kanji": 4, "components": 3, "topo_ordered": 4,
                     "components_with_meanings": 3}
    row = conn.execute("SELECT * FROM kanji_items WHERE kanji='唱'").fetchone()
    assert row["jlpt_level"] == 1
    assert json.loads(row["components"]) == ["口", "日"]
    assert row["topo_order"] == 3  # 0-indexed position in topo.txt


def test_kanji_without_decomposition_gets_self_component(tmp_path):
    conn = make_conn(tmp_path)
    ingest_kanji(conn, FIX)
    row = conn.execute("SELECT components FROM kanji_items WHERE kanji='一'").fetchone()
    assert json.loads(row["components"]) == ["一"]
