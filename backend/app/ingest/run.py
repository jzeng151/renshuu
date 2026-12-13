import sys
from pathlib import Path
from app.db import connect, init_db, DEFAULT_DB
from app.ingest.vocab import ingest_all_vocab
from app.ingest.kanji import ingest_kanji

VERIFIED_KANJI = {5: 79, 4: 166, 3: 367, 2: 367, 1: 1232}
# Post cross-level-dedup counts (see Task 4 note): per-file audit had N2=1898;
# 96 N2 entries also live in easier-level files and are kept there instead.
VERIFIED_VOCAB_EXPR = {5: 710, 4: 666, 3: 2103, 2: 1802, 1: 2685}
# Guards against a truncated/partial topo.txt silently NULLing topo_order on
# re-ingest (INSERT OR REPLACE), which would shrink the lesson candidate pool.
VERIFIED_TOPO_ORDERED = 2310
VERIFIED_COMPONENTS = 253
# All but マ and ユ, which are pure shapes with no meaning.
VERIFIED_COMPONENT_MEANINGS = 251


def run_ingest(conn, src_dir):
    src = Path(src_dir)
    ingest_all_vocab(conn, src / "vocab")
    kstats = ingest_kanji(conn, src / "kanji", src / "unicode")
    kanji_by_level = dict(conn.execute(
        "SELECT jlpt_level, COUNT(*) FROM kanji_items WHERE jlpt_level IS NOT NULL GROUP BY jlpt_level"))
    vocab_expr = dict(conn.execute(
        "SELECT jlpt_level, COUNT(DISTINCT expression) FROM vocab_items"
        " WHERE supplemental=0 GROUP BY jlpt_level"))
    return {"kanji_by_level": kanji_by_level,
            "vocab_expr_by_level": vocab_expr,
            "components": kstats["components"],
            "components_with_meanings": kstats["components_with_meanings"],
            "topo_ordered": kstats["topo_ordered"]}


def main():
    root = Path(__file__).resolve().parents[3]
    conn = connect(DEFAULT_DB)
    init_db(conn)
    report = run_ingest(conn, root / "data" / "sources")
    drift = []
    if report["kanji_by_level"] != VERIFIED_KANJI:
        drift.append(f"kanji {report['kanji_by_level']} != {VERIFIED_KANJI}")
    if report["vocab_expr_by_level"] != VERIFIED_VOCAB_EXPR:
        drift.append(f"vocab {report['vocab_expr_by_level']} != {VERIFIED_VOCAB_EXPR}")
    if report["topo_ordered"] != VERIFIED_TOPO_ORDERED:
        drift.append(f"topo {report['topo_ordered']} != {VERIFIED_TOPO_ORDERED}")
    if report["components"] != VERIFIED_COMPONENTS:
        drift.append(f"components {report['components']} != {VERIFIED_COMPONENTS}")
    if report["components_with_meanings"] != VERIFIED_COMPONENT_MEANINGS:
        drift.append(f"component meanings {report['components_with_meanings']}"
                     f" != {VERIFIED_COMPONENT_MEANINGS}")
    if drift:
        print("UPSTREAM DRIFT:\n" + "\n".join(drift))
        sys.exit(1)
    print(f"ingest ok: {report}")


if __name__ == "__main__":
    main()
