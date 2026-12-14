import json
from pathlib import Path

from app.engine.fluency import aggregate_metrics, compute_metrics

FIX = Path(__file__).parent / "fixtures"


def test_golden_fixture():
    data = json.loads((FIX / "fluency_golden.json").read_text(encoding="utf-8"))
    m = compute_metrics(data["words"])
    exp = data["expected"]
    assert abs(m["speaking_time_s"] - exp["speaking_time_s"]) < 0.01
    assert m["self_repairs"] == exp["self_repairs"]
    assert m["filled_pauses"] == exp["filled_pauses"]
    assert round(m["mid_clause_pauses_per_min"] * m["speaking_time_s"] / 60) == exp["mid_clause_pauses"]
    assert m["morae_per_min"] > 0


def test_empty_input():
    m = compute_metrics([])
    assert m["speaking_time_s"] == 0 and m["morae_per_min"] == 0


def test_only_gaps_longer_than_a_quarter_second_count_as_pauses():
    words = [{"w": "映画", "start": 0, "end": 0.25},
             {"w": "を", "start": 0.5, "end": 0.6},
             {"w": "見た", "start": 0.9, "end": 1}]
    metrics = compute_metrics(words)
    assert metrics["mean_pause_ms"] == 300
    assert metrics["mid_clause_pauses_per_min"] == 60


def test_digit_tokens_contribute_zero_morae():
    assert compute_metrics([{"w": "30", "start": 0, "end": 1}])["morae_per_min"] == 0
    assert compute_metrics([{"w": "30分", "start": 0, "end": 1}])["morae_per_min"] == 120


def test_aggregate_across_segments_sums_time_and_morae():
    seg = [{"w": "昨日", "start": 0.0, "end": 0.5},
           {"w": "見ました。", "start": 0.6, "end": 1.2}]
    one = compute_metrics(seg)
    two = aggregate_metrics([seg, seg])
    assert abs(two["speaking_time_s"] - 2 * one["speaking_time_s"]) < 0.01
    assert abs(two["morae_per_min"] - one["morae_per_min"]) < 1.0


def test_zero_duration_returns_zero_metrics():
    m = compute_metrics([{"w": "はい", "start": 1.0, "end": 1.0}])
    assert m == {"speaking_time_s": 0, "morae_per_min": 0,
                 "mid_clause_pauses_per_min": 0, "mean_pause_ms": 0,
                 "self_repairs": 0, "filled_pauses": 0}


def test_punctuation_duplicates_not_self_repairs():
    words = [{"w": "。", "start": 0.0, "end": 0.1},
             {"w": "。", "start": 0.2, "end": 0.3},
             {"w": "映画", "start": 0.4, "end": 0.8},
             {"w": "映画", "start": 0.9, "end": 1.3}]
    assert compute_metrics(words)["self_repairs"] == 1
