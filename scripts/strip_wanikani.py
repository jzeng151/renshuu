"""Remove WaniKani-derived fields from the downloaded kanji dataset.

davidluzgouveia/kanji-data adds wk_* fields taken from the WaniKani API. That
content is not covered by the dataset's MIT licence and the app does not use
it, so it is stripped after download. KANJIDIC-derived fields are kept as-is.
"""
import json
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[1] / "data" / "sources" / "kanji" / "kanji.json"


def _dump(data):
    # Match the upstream layout: 4-space indented objects, compact arrays.
    lines = ["{"]
    items = list(data.items())
    for i, (ch, entry) in enumerate(items):
        lines.append(f"    {json.dumps(ch, ensure_ascii=False)}: {{")
        fields = list(entry.items())
        for j, (key, value) in enumerate(fields):
            text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            comma = "," if j < len(fields) - 1 else ""
            lines.append(f"        {json.dumps(key)}: {text}{comma}")
        lines.append("    }" + ("," if i < len(items) - 1 else ""))
    lines.append("}")
    return "\n".join(lines) + "\n"


def strip(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    removed = 0
    for entry in data.values():
        for key in [k for k in entry if k.startswith("wk_")]:
            del entry[key]
            removed += 1
    path.write_text(_dump(data), encoding="utf-8", newline="\n")
    return len(data), removed


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    n, removed = strip(target)
    print(f"{target.name}: {n} kanji, removed {removed} WaniKani fields")
