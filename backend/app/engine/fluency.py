import re
from app.engine.morphology import analyze, mora_count

PAUSE_MS = 250
FILLERS = {"えっと", "ええと", "あの", "あのー", "まあ", "うーん"}
CLAUSE_ENDS = tuple("。、！？!?")
CLAUSE_PARTICLES = {"ね", "よ", "か", "が", "けど", "から", "ので", "て"}
ORTHO_RE = re.compile(r"[ぁ-んァ-ヶー一-龯]")

ZERO = {"speaking_time_s": 0, "morae_per_min": 0, "mid_clause_pauses_per_min": 0,
        "mean_pause_ms": 0, "self_repairs": 0, "filled_pauses": 0}


def _is_boundary(word):
    w = word.rstrip()
    return w.endswith(CLAUSE_ENDS) or w in CLAUSE_PARTICLES


def _totals(words):
    speaking_time = words[-1]["end"] - words[0]["start"]
    text = "".join(w["w"] for w in words if w["w"] not in FILLERS)
    morae = sum(mora_count(t["reading"]) for t in analyze(text) if t["reading"])
    pauses, mid_clause = [], 0
    for a, b in zip(words, words[1:]):
        gap_ms = (b["start"] - a["end"]) * 1000
        if gap_ms > PAUSE_MS:
            pauses.append(gap_ms)
            if not _is_boundary(a["w"]):
                mid_clause += 1
    self_repairs = sum(1 for a, b in zip(words, words[1:])
                       if a["w"] == b["w"] and a["w"] not in FILLERS
                       and ORTHO_RE.search(a["w"]))
    fillers = sum(1 for w in words if w["w"] in FILLERS)
    return {"speaking_time_s": speaking_time, "morae": morae, "pauses": pauses,
            "mid_clause": mid_clause, "self_repairs": self_repairs,
            "filled_pauses": fillers}


def _finish(t):
    if t["speaking_time_s"] <= 0:
        return dict(ZERO)
    minutes = t["speaking_time_s"] / 60.0
    return {"speaking_time_s": round(t["speaking_time_s"], 2),
            "morae_per_min": round(t["morae"] / minutes, 1),
            "mid_clause_pauses_per_min": round(t["mid_clause"] / minutes, 2),
            "mean_pause_ms": round(sum(t["pauses"]) / len(t["pauses"]), 0) if t["pauses"] else 0,
            "self_repairs": t["self_repairs"],
            "filled_pauses": t["filled_pauses"]}


def compute_metrics(words):
    # Assumes ONE continuous recording. For multi-recording conversations use
    # aggregate_metrics: per-file ASR timestamps restart at zero, so
    # concatenated word lists inflate every per-minute rate.
    if not words:
        return dict(ZERO)
    return _finish(_totals(words))


def aggregate_metrics(segments):
    segs = [s for s in segments if s]
    if not segs:
        return dict(ZERO)
    total = {"speaking_time_s": 0.0, "morae": 0, "pauses": [], "mid_clause": 0,
             "self_repairs": 0, "filled_pauses": 0}
    for words in segs:
        t = _totals(words)
        total["speaking_time_s"] += t["speaking_time_s"]
        total["morae"] += t["morae"]
        total["pauses"].extend(t["pauses"])
        total["mid_clause"] += t["mid_clause"]
        total["self_repairs"] += t["self_repairs"]
        total["filled_pauses"] += t["filled_pauses"]
    return _finish(total)
