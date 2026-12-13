from pathlib import Path

from app.db import connect, init_db
from app.ingest.run import (
    VERIFIED_COMPONENT_MEANINGS,
    VERIFIED_COMPONENTS,
    VERIFIED_KANJI,
    VERIFIED_TOPO_ORDERED,
    VERIFIED_VOCAB_EXPR,
    run_ingest,
)

SRC = Path(__file__).resolve().parents[2] / "data" / "sources"


def test_full_ingest_matches_verified_counts(tmp_path):
    conn = connect(tmp_path / "full.db"); init_db(conn)
    conn.execute("INSERT INTO vocab_items(expression,reading,meaning,jlpt_level,supplemental)"
                 " VALUES ('レシート','レシート','receipt',5,1)")
    report = run_ingest(conn, SRC)
    assert report["kanji_by_level"] == VERIFIED_KANJI
    assert report["vocab_expr_by_level"] == VERIFIED_VOCAB_EXPR
    assert report["components"] == VERIFIED_COMPONENTS
    assert report["components_with_meanings"] == VERIFIED_COMPONENT_MEANINGS
    assert report["topo_ordered"] == VERIFIED_TOPO_ORDERED
