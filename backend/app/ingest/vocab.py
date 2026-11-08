import csv
from pathlib import Path


def ingest_vocab_file(conn, path, level):
    inserted = 0
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    for row in rows[1:]:  # skip header
        if len(row) < 3:
            raise ValueError(f"{path}: expected >=3 columns, got {row}")
        expression, reading, meaning = row[0].strip(), row[1].strip(), row[2].strip()
        cur = conn.execute(
            "INSERT OR IGNORE INTO vocab_items(expression, reading, meaning, jlpt_level) VALUES (?,?,?,?)",
            (expression, reading, meaning, level))
        inserted += cur.rowcount
    conn.commit()
    return inserted


def ingest_all_vocab(conn, src_dir):
    counts = {}
    for level in (5, 4, 3, 2, 1):
        counts[level] = ingest_vocab_file(conn, Path(src_dir) / f"n{level}.csv", level)
    return counts
