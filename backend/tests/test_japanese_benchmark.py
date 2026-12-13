import json

import pytest

from scripts import japanese_benchmark
from scripts.japanese_benchmark import (
    app_prompts,
    build_messages,
    describe_conversation,
    match_errors,
    score_correction,
    summarize,
)


def expected(learner="高いでした", pattern="高かったです", kind="grammar"):
    return {"type": kind, "learner_form": learner, "accepted_correction_patterns": [pattern]}


def prediction(learner="高いでした", correction="高かったです", kind="grammar"):
    return {"type": kind, "learner_form": learner, "corrected_form": correction, "note": "過去形"}


def output(errors, register_ok=True):
    return json.dumps({"errors": errors, "register_ok": register_ok}, ensure_ascii=False)


@pytest.mark.parametrize(('failure', 'status'), [(None, 0), ('connection lost', 2)])
def test_resuming_completed_cases_preserves_exit_status_without_retry(tmp_path, monkeypatch, failure, status):
    path = tmp_path / 'report.json'
    args = ['--model', 'test', '--section', 'conversation', '--limit', '1', '--output', str(path)]
    replies = iter([None, failure])

    def post(*_):
        error = next(replies)
        return {'error': error, 'wall_seconds': 0.25,
                'response': None if error else {'done': True, 'message': {'content': 'はい。'}}}

    monkeypatch.setattr(japanese_benchmark, 'post_json', post)
    assert japanese_benchmark.main(args) == status
    saved = path.read_bytes()
    assert json.loads(saved)['summary']['request_failures'] == int(failure is not None)
    assert japanese_benchmark.main(args) == status
    assert path.read_bytes() == saved


def test_correction_requires_type_mention_and_correct_replacement():
    case = {"expected_errors": [expected()]}
    assert score_correction(case, output([prediction()]))["strict_pass"]
    for wrong in (prediction(kind="lexical"), prediction(learner="安いでした"),
                  prediction(correction="高いでした")):
        score = score_correction(case, output([wrong]))
        assert score["matched_errors"] == 0
        assert score["missed_errors"] == 1
        assert score["unmatched_flags"] == 1
        assert not score["strict_pass"]


@pytest.mark.parametrize("content", [None, "oops", '[]', '{}', '{"errors":[]}',
    '{"errors":[],"register_ok":"true"}', '{"errors":{},"register_ok":true}',
    '{"errors":[{"type":"grammar"}],"register_ok":true}',
    '{"errors":[{"type":[]}],"register_ok":true}',
    '```json\n{"errors":[],"register_ok":true}\n```'])
def test_invalid_clean_control_cannot_be_scored_as_success(content):
    score = score_correction({"expected_errors": []}, content)
    assert not score["valid_output"]
    assert not score["strict_pass"]
    assert score["validation_error"]


def test_clean_control_flags_and_invalids_remain_distinct():
    case = {"expected_errors": []}
    assert score_correction(case, output([]))["strict_pass"]
    for content in (output([prediction()]), output([], register_ok=False)):
        score = score_correction(case, content)
        assert score["valid_output"]
        assert score["clean_control_false_flag"]
        assert not score["strict_pass"]
    invalid = score_correction(case, "broken")
    assert not invalid["clean_control_false_flag"]
    assert not invalid["strict_pass"]


def test_extra_or_duplicate_flags_do_not_receive_duplicate_credit():
    score = score_correction({"expected_errors": [expected()]}, output([prediction(), prediction()]))
    assert score["matched_errors"] == 1
    assert score["unmatched_flags"] == 1
    assert not score["strict_pass"]
    score = score_correction({"expected_errors": [expected(), expected()]}, output([prediction()]))
    assert score["matched_errors"] == 1
    assert score["missed_errors"] == 1


def test_matching_handles_overlapping_accepted_alternatives():
    expectations = [expected(pattern="高かった|安かった"), expected(pattern="高かった")]
    predictions = [prediction(correction="高かった"), prediction(correction="安かった")]
    assert len(match_errors(expectations, predictions)) == 2


def test_register_mismatch_is_measured_even_if_error_list_matches():
    case = {"expected_errors": [expected(kind="register")]}
    score = score_correction(case, output([prediction(kind="register")], register_ok=True))
    assert score["matched_errors"] == 1
    assert not score["strict_pass"]
    assert not score["register_status_correct"]
    assert score_correction(case, output([prediction(kind="register")], False))["strict_pass"]


def test_messages_use_current_app_prompts_and_the_actual_scene():
    prompts = app_prompts()
    case = {"scene": "駅で店員に道を聞く", "register": "polite", "utterance": "高いでした。"}
    messages = build_messages("correction", case, prompts)
    assert messages[0]["content"] == prompts["grader_system"]
    assert case["scene"] in messages[1]["content"]
    case.update(persona="あなたは駅員です。", messages=[{"role": "assistant", "content": "はい。"}],
                user_text="出口はどこですか。")
    messages = build_messages("conversation", case, prompts)
    assert case["scene"] in messages[0]["content"]
    assert prompts["register_labels"]["polite"] in messages[0]["content"]
    assert messages[-2] == case["messages"][0]
    assert messages[-1] == {"role": "user", "content": case["user_text"]}


def test_conversation_counts_do_not_claim_japanese_quality():
    description = describe_conversation("<think>test</think>はい。そうです！行きますか？")
    assert description["contains_japanese_script"]
    assert description["sentence_terminator_count"] == 3
    assert description["exceeds_app_sentence_limit"]
    assert description["contains_think_tags"]
    assert not description["quality_scored"]
    assert not describe_conversation(None)["nonempty"]


def test_summary_keeps_failed_clean_controls_in_the_denominator():
    case = {"expected_errors": []}
    results = [{"section": "correction", "case": case,
                "score": score_correction(case, content),
                "request_result": {"error": None, "wall_seconds": 1.0}}
               for content in (output([]), output([prediction()]), "malformed")]
    summary = summarize(results)["correction"]
    assert summary["clean_controls"] == 3
    assert summary["clean_control_strict_passes"] == 1
    assert summary["clean_controls_with_false_flags"] == 1
    assert summary["clean_controls_invalid"] == 1
    assert summary["invalid_outputs"] == 1
