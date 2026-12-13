import re
import unicodedata
from pathlib import Path

STAND_INS = {"｜": "丨", "ノ": "丿", "ハ": "八", "ヨ": "彐", "𠆢": "人", "丷": "八"}

_LABEL = re.compile(r"radical|^variant of\b", re.IGNORECASE)
_NAME_SUFFIX = re.compile(r" (ONE|TWO|THREE|FOUR)$")
MAX_MEANINGS = 3


def _ucd_rows(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            yield [field.strip() for field in line.split(";")]


def load_equivalents(path):
    out = {}
    for cps, target in _ucd_rows(path):
        first, _, last = cps.partition("..")
        for cp in range(int(first, 16), int(last or first, 16) + 1):
            out[chr(cp)] = chr(int(target, 16))
    return out


def load_kangxi(path):
    return {chr(int(uni, 16)): chr(int(kangxi, 16))
            for _num, kangxi, uni in _ucd_rows(path) if kangxi}


def _unicode_radical_name(ch):
    name = unicodedata.name(ch, "")
    for prefix in ("CJK RADICAL ", "KANGXI RADICAL "):
        if name.startswith(prefix):
            name = _NAME_SUFFIX.sub("", name[len(prefix):]).replace("SIMPLIFIED ", "")
            return name.title()
    return None


def component_meanings(comp, kanji, equivalents, kangxi):
    candidates = [comp]
    for table in (STAND_INS, equivalents):
        if comp in table:
            candidates.append(table[comp])
    for ch in candidates:
        glosses = [m for m in (kanji.get(ch) or {}).get("meanings") or []
                   if not _LABEL.search(m)]
        if glosses:
            return glosses[:MAX_MEANINGS]
    for ch in candidates:
        variants = [r for r, uni in equivalents.items() if uni == ch]
        for source in [ch, kangxi.get(ch), *variants]:
            name = _unicode_radical_name(source) if source else None
            if name:
                return [name]
    return []
