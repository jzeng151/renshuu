import json
from pathlib import Path

from app.ingest.components import component_meanings, load_equivalents, load_kangxi


def ingest_kanji(conn, src_dir, unicode_dir=None):
    src = Path(src_dir)
    kanji = json.loads((src / "kanji.json").read_text(encoding="utf-8"))
    krad = {e["literal"]: e["components"]
            for e in json.loads((src / "krad.json").read_text(encoding="utf-8"))}
    comps = json.loads((src / "krad_components.json").read_text(encoding="utf-8"))
    topo = [ch for ch in (src / "topo.txt").read_text(encoding="utf-8") if not ch.isspace()]
    topo_index = {ch: i for i, ch in enumerate(topo)}
    equivalents, kangxi = {}, {}
    if unicode_dir is not None:
        ucd = Path(unicode_dir)
        equivalents = load_equivalents(ucd / "EquivalentUnifiedIdeograph.txt")
        kangxi = load_kangxi(ucd / "CJKRadicals.txt")

    for entry in comps:
        meanings = component_meanings(entry["component"], kanji, equivalents, kangxi)
        # Upsert so re-ingesting an existing database fills in meanings
        # without resetting which components have been taught.
        conn.execute(
            "INSERT INTO components(component, strokes, meanings) VALUES (?,?,?)"
            " ON CONFLICT(component) DO UPDATE SET"
            " strokes=excluded.strokes, meanings=excluded.meanings",
            (entry["component"], int(entry["strokeCount"]),
             json.dumps(meanings, ensure_ascii=False)))

    n_topo = 0
    for ch, meta in kanji.items():
        components = krad.get(ch, [ch])
        order = topo_index.get(ch)
        if order is not None:
            n_topo += 1
        conn.execute(
            "INSERT OR REPLACE INTO kanji_items"
            "(kanji, jlpt_level, strokes, meanings, on_readings, kun_readings, components, topo_order)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (ch, meta.get("jlpt_new"), meta.get("strokes"),
             json.dumps(meta.get("meanings", []), ensure_ascii=False),
             json.dumps(meta.get("readings_on", []), ensure_ascii=False),
             json.dumps(meta.get("readings_kun", []), ensure_ascii=False),
             json.dumps(components, ensure_ascii=False), order))
    conn.commit()
    n_comp = conn.execute("SELECT COUNT(*) FROM components").fetchone()[0]
    n_comp_meanings = conn.execute(
        "SELECT COUNT(*) FROM components WHERE meanings != '[]'").fetchone()[0]
    n_kanji = conn.execute("SELECT COUNT(*) FROM kanji_items").fetchone()[0]
    return {"kanji": n_kanji, "components": n_comp, "topo_ordered": n_topo,
            "components_with_meanings": n_comp_meanings}
