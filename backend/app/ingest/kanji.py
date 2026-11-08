import json
from pathlib import Path


def ingest_kanji(conn, src_dir):
    src = Path(src_dir)
    kanji = json.loads((src / "kanji.json").read_text(encoding="utf-8"))
    krad = {e["literal"]: e["components"]
            for e in json.loads((src / "krad.json").read_text(encoding="utf-8"))}
    comps = json.loads((src / "krad_components.json").read_text(encoding="utf-8"))
    topo = [ch for ch in (src / "topo.txt").read_text(encoding="utf-8") if not ch.isspace()]
    topo_index = {ch: i for i, ch in enumerate(topo)}

    for entry in comps:
        conn.execute(
            "INSERT OR IGNORE INTO components(component, strokes) VALUES (?,?)",
            (entry["component"], int(entry["strokeCount"])))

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
    n_kanji = conn.execute("SELECT COUNT(*) FROM kanji_items").fetchone()[0]
    return {"kanji": n_kanji, "components": n_comp, "topo_ordered": n_topo}
