import json
import sqlite3

from app.db import connect, init_db
from app.ingest.components import component_meanings, load_equivalents, load_kangxi
from app.ingest.kanji import ingest_kanji
from test_ingest_kanji import FIX

KANJI = {
    "人": {"meanings": ["Person"]},
    "亻": {"meanings": ["Radical Number 9"]},
    "丿": {"meanings": ["Katakana No Radical (no. 4)"]},
    "八": {"meanings": ["Eight", "Eight Radical (no. 12)"]},
    "耂": {"meanings": ["Variant Of Radical 125"]},
    "氵": {"meanings": ["Water", "Water Radical (no. 85)"]},
    "子": {"meanings": ["Child", "Sign Of The Rat", "11pm-1am", "Extra"]},
}
EQUIVALENTS = {"⺅": "亻", "⺡": "氵", "⺹": "耂", "⺔": "彑"}
KANGXI = {"丿": "⼃", "人": "⼈"}


def meanings(ch):
    return component_meanings(ch, KANJI, EQUIVALENTS, KANGXI)


def test_component_that_is_a_kanji_uses_kanjidic_meanings_capped():
    assert meanings("子") == ["Child", "Sign Of The Rat", "11pm-1am"]


def test_radical_labels_are_dropped():
    assert meanings("八") == ["Eight"]


def test_supplement_radical_resolves_through_unicode_equivalent():
    assert meanings("⺡") == ["Water"]


def test_label_only_equivalent_falls_back_to_unicode_radical_name():
    assert meanings("⺅") == ["Person"]
    assert meanings("⺹") == ["Old"]


def test_krad_stand_ins_resolve_to_their_radical():
    assert meanings("ハ") == ["Eight"]
    assert meanings("𠆢") == ["Person"]
    assert meanings("ノ") == ["Slash"]  # label-only gloss -> Kangxi radical name


def test_unified_variant_uses_its_supplement_radical_name():
    assert meanings("彑") == ["Snout"]


def test_pure_shapes_have_no_meaning():
    assert meanings("マ") == [] and meanings("ユ") == []


def test_ucd_loaders_parse_ranges_and_comments(tmp_path):
    eui = tmp_path / "eui.txt"
    eui.write_text("# header\n2E85       ; 4EBB  # CJK RADICAL PERSON\n"
                   "2E8C..2E8D ; 5C0F  # [2] SMALL\n", encoding="utf-8")
    rad = tmp_path / "rad.txt"
    rad.write_text("# header\n4; 2F03; 4E3F\n90'; ; 4E2C\n", encoding="utf-8")
    assert load_equivalents(eui) == {"⺅": "亻", "⺌": "小", "⺍": "小"}
    assert load_kangxi(rad) == {"丿": "⼃"}


def test_ingest_stores_component_meanings(tmp_path):
    conn = connect(tmp_path / "t.db"); init_db(conn)
    ingest_kanji(conn, FIX)
    row = conn.execute("SELECT meanings FROM components WHERE component='口'").fetchone()
    assert json.loads(row["meanings"]) == ["mouth"]


def test_reingest_fills_meanings_and_keeps_taught(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE components(component TEXT PRIMARY KEY,"
                " strokes INTEGER NOT NULL, taught INTEGER NOT NULL DEFAULT 0)")
    old.execute("INSERT INTO components VALUES ('口', 3, 1)")
    old.commit(); old.close()
    conn = connect(path); init_db(conn)  # migration adds the column
    ingest_kanji(conn, FIX)
    row = conn.execute("SELECT taught, meanings FROM components WHERE component='口'").fetchone()
    assert row["taught"] == 1 and json.loads(row["meanings"]) == ["mouth"]
