"""Run a small, locally authored Japanese tutor evaluation against Ollama.

This measures raw model replies using the application's current prompt constants.
It does not exercise speech, the vocabulary gate, simplification, or fallback lines.
It is not a standardized Japanese-language benchmark. Conversation measurements
are descriptive only; naturalness and pedagogical quality need separate review.

Example (from the repository root)::

    python backend/scripts/japanese_benchmark.py --model qwen3:8b \
        --output artifacts/japanese-benchmark/qwen3-8b.json

An existing output resumes only when the complete run configuration matches.
Transport/model failures remain recorded rather than being silently retried.
Use a new output path to repeat failed cases or compare configurations.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import statistics
import time
import unicodedata
import urllib.error
import urllib.request


BACKEND = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = BACKEND / "tests" / "fixtures" / "japanese_tutor_eval.json"
VALID_TYPES = {"lexical", "grammar", "register"}
RUNNER_VERSION = 1
METRIC_FIELDS = (
    "total_duration", "load_duration", "prompt_eval_count",
    "prompt_eval_duration", "eval_count", "eval_duration", "done_reason",
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def constant_from_source(path, name):
    """Read the actual app constant without importing unrelated native libraries."""
    for node in ast.parse(path.read_text(encoding="utf-8-sig")).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing literal constant {name} in {path}")


def app_prompts():
    return {
        "grader_system": constant_from_source(
            BACKEND / "app/engine/grader.py", "GRADER_SYSTEM"),
        "grader_schema": constant_from_source(
            BACKEND / "app/engine/grader.py", "GRADER_SCHEMA"),
        "conversation_system": constant_from_source(
            BACKEND / "app/engine/conversation.py", "SYSTEM_TEMPLATE"),
        "register_labels": constant_from_source(
            BACKEND / "app/engine/conversation.py", "REGISTER_LABELS"),
    }


def normalized(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def validate_correction(value):
    if not isinstance(value, dict):
        return "Model JSON must be an object."
    if not isinstance(value.get("errors"), list):
        return "errors must be an array."
    if type(value.get("register_ok")) is not bool:
        return "register_ok must be a JSON boolean."
    if len(value["errors"]) > 5:
        return "errors exceeds the prompt's maximum of five."
    for index, error in enumerate(value["errors"]):
        if (not isinstance(error, dict) or not isinstance(error.get("type"), str)
                or error["type"] not in VALID_TYPES):
            return f"errors[{index}] has an invalid type."
        for field in ("learner_form", "corrected_form", "note"):
            if not isinstance(error.get(field), str) or not error[field].strip():
                return f"errors[{index}].{field} must be a nonempty string."
    return None


def error_matches(expected, prediction):
    """All three criteria must match; mentioning the error alone is insufficient."""
    return (
        prediction["type"] == expected["type"]
        and normalized(expected["learner_form"]) in normalized(prediction["learner_form"])
        and any(re.search(pattern, prediction["corrected_form"])
                for pattern in expected["accepted_correction_patterns"])
    )


def match_errors(expected, predictions):
    """Maximum one-to-one matching prevents duplicate credit for one prediction."""
    owners = {}

    def assign(expected_index, visited):
        for prediction_index, prediction in enumerate(predictions):
            if prediction_index in visited or not error_matches(expected[expected_index], prediction):
                continue
            visited.add(prediction_index)
            if prediction_index not in owners or assign(owners[prediction_index], visited):
                owners[prediction_index] = expected_index
                return True
        return False

    for index in range(len(expected)):
        assign(index, set())
    return [{"expected_index": expected_index, "prediction_index": prediction_index}
            for prediction_index, expected_index in sorted(owners.items())]


def score_correction(case, content):
    expected = case["expected_errors"]
    score = {
        "valid_output": False, "validation_error": None,
        "expected_errors": len(expected), "predicted_errors": 0,
        "matched_errors": 0, "missed_errors": len(expected),
        "unmatched_flags": 0, "matches": [], "strict_pass": False,
        "clean_control": not expected, "clean_control_false_flag": False,
        "register_status_correct": False,
    }
    try:
        value = json.loads(content)
    except (json.JSONDecodeError, TypeError) as error:
        score["validation_error"] = f"Invalid JSON: {error}"
        return score
    validation_error = validate_correction(value)
    if validation_error:
        score["validation_error"] = validation_error
        return score
    predictions = value["errors"]
    matches = match_errors(expected, predictions)
    expected_register_ok = not any(error["type"] == "register" for error in expected)
    score.update({
        "valid_output": True,
        "predicted_errors": len(predictions),
        "matched_errors": len(matches),
        "missed_errors": len(expected) - len(matches),
        "unmatched_flags": len(predictions) - len(matches),
        "matches": matches,
        "clean_control_false_flag": not expected and (
            bool(predictions) or not value["register_ok"]),
        "register_status_correct": value["register_ok"] == expected_register_ok,
        "strict_pass": len(matches) == len(expected) == len(predictions)
        and value["register_ok"] == expected_register_ok,
    })
    return score


def describe_conversation(content):
    text = content if isinstance(content, str) else ""
    return {
        "nonempty": bool(text.strip()),
        "character_count": len(text),
        "contains_japanese_script": bool(re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text)),
        "sentence_terminator_count": sum(text.count(mark) for mark in "。！？!?"),
        "exceeds_app_sentence_limit": sum(text.count(mark) for mark in "。！？!?") > 2,
        "contains_think_tags": bool(re.search(r"</?think>", text)),
        "quality_scored": False,
    }


def build_messages(section, case, prompts):
    if section == "correction":
        return [
            {"role": "system", "content": prompts["grader_system"]},
            {"role": "user", "content": (
                f"場面: {case['scene']} / 期待される話し方: {case['register']}"
                f"\n\n学習者の発話:\n{case['utterance']}")},
        ]
    # Scene belongs in the persona, as with the application's scenario personas.
    system = prompts["conversation_system"].format(
        persona=f"{case['persona']}\n場面: {case['scene']}",
        targets="(なし)", register_label=prompts["register_labels"][case["register"]],
    )
    return ([{"role": "system", "content": system}]
            + case["messages"] + [{"role": "user", "content": case["user_text"]}])


def post_json(base_url, path, payload, timeout):
    """Preserve malformed JSON, HTTP bodies, and timing even on failed requests."""
    started = time.perf_counter()
    result = {"started_at": utc_now(), "request": payload,
              "http_status": None, "raw_body": None, "response": None, "error": None}
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result["http_status"] = response.status
            result["raw_body"] = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        result["http_status"] = error.code
        result["raw_body"] = error.read().decode("utf-8", errors="replace")
        result["error"] = f"HTTP {error.code}: {error.reason}"
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        result["error"] = f"{type(error).__name__}: {error}"
    result["wall_seconds"] = round(time.perf_counter() - started, 6)
    if result["raw_body"] is not None:
        try:
            result["response"] = json.loads(result["raw_body"])
        except json.JSONDecodeError as error:
            result["error"] = result["error"] or f"Invalid HTTP response JSON: {error}"
    response = result["response"]
    if isinstance(response, dict):
        if response.get("error"):
            result["error"] = result["error"] or str(response["error"])
        result["ollama_metrics"] = {field: response[field] for field in METRIC_FIELDS if field in response}
    return result


def response_content(result):
    if result["error"]:
        return None
    response = result["response"]
    if not isinstance(response, dict) or not isinstance(response.get("message"), dict):
        result["error"] = "Missing message in Ollama response."
        return None
    content = response["message"].get("content")
    if not isinstance(content, str):
        result["error"] = "Missing string message.content in Ollama response."
        return None
    if response.get("done") is not True:
        result["error"] = "Ollama did not mark its response complete."
        return None
    return content


def latency_summary(values):
    if not values:
        return {"count": 0}
    ordered = sorted(values)
    return {"count": len(values), "median_seconds": round(statistics.median(values), 3),
            "p95_seconds": round(ordered[max(0, (95 * len(values) + 99) // 100 - 1)], 3),
            "min_seconds": round(min(values), 3), "max_seconds": round(max(values), 3)}


def summarize(results):
    corrections = [result for result in results if result["section"] == "correction"]
    conversations = [result for result in results if result["section"] == "conversation"]
    scores = [result["score"] for result in corrections]
    expected = sum(score["expected_errors"] for score in scores)
    matched = sum(score["matched_errors"] for score in scores)
    predicted = sum(score["predicted_errors"] for score in scores)
    by_type = {}
    for error_type in sorted(VALID_TYPES):
        total = hits = 0
        for result in corrections:
            case_errors = result["case"]["expected_errors"]
            total += sum(error["type"] == error_type for error in case_errors)
            hits += sum(case_errors[match["expected_index"]]["type"] == error_type
                        for match in result["score"]["matches"])
        by_type[error_type] = {"expected": total, "matched": hits}
    return {
        "completed_cases": len(results),
        "request_failures": sum(bool(result["request_result"]["error"]) for result in results),
        "correction": {
            "cases": len(scores), "strict_passes": sum(score["strict_pass"] for score in scores),
            "invalid_outputs": sum(not score["valid_output"] for score in scores),
            "expected_errors": expected, "matched_errors": matched,
            "missed_errors": expected - matched,
            "predicted_errors_in_valid_outputs": predicted,
            "unmatched_flags_in_valid_outputs": sum(score["unmatched_flags"] for score in scores),
            "recall": matched / expected if expected else None,
            "precision_in_valid_outputs": matched / predicted if predicted else None,
            "clean_controls": sum(score["clean_control"] for score in scores),
            "clean_control_strict_passes": sum(score["clean_control"] and score["strict_pass"] for score in scores),
            "clean_controls_with_false_flags": sum(score["clean_control_false_flag"] for score in scores),
            "clean_controls_invalid": sum(score["clean_control"] and not score["valid_output"] for score in scores),
            "by_type": by_type,
        },
        "conversation": {
            "cases": len(conversations), "quality_scored": False,
            "nonempty": sum(result["score"]["nonempty"] for result in conversations),
            "contains_japanese_script": sum(result["score"]["contains_japanese_script"] for result in conversations),
            "exceeds_app_sentence_limit": sum(result["score"]["exceeds_app_sentence_limit"] for result in conversations),
        },
        "latency_seconds_after_warmup": {
            section: latency_summary([result["request_result"]["wall_seconds"] for result in results
                                      if result["section"] == section and not result["request_result"]["error"]])
            for section in ("correction", "conversation")
        },
        "limitations": [
            "Locally authored small diagnostic set; not a standardized or independently validated benchmark.",
            "Regex scoring is strict and can miss valid alternative corrections; review unmatched responses.",
            "Unmatched flags may be legitimate additional feedback; they need human/AI review.",
            "Naturalness, teaching quality, speech quality, and end-to-end application latency are not scored.",
            "Invalid outputs never pass; precision counts only schema-valid predictions. Inspect invalid counts too.",
            "A separate warmup precedes every invocation; case latency is not guaranteed free of model reloads.",
        ],
    }


def save_output(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_dataset(path):
    raw = path.read_bytes()
    dataset = json.loads(raw.decode("utf-8-sig"))
    seen = set()
    for section in ("correction", "conversation"):
        for case in dataset[f"{section}_cases"]:
            key = (section, case["id"])
            if key in seen:
                raise ValueError(f"Duplicate case identifier: {key}")
            seen.add(key)
            if case["register"] not in {"casual", "polite", "keigo"}:
                raise ValueError(f"Unsupported register: {case['id']}")
            for expected in case.get("expected_errors", []):
                if expected["type"] not in VALID_TYPES or not expected["learner_form"].strip():
                    raise ValueError(f"Invalid expected error: {case['id']}")
                if not expected["accepted_correction_patterns"]:
                    raise ValueError(f"Missing accepted correction patterns: {case['id']}")
                for pattern in expected["accepted_correction_patterns"]:
                    re.compile(pattern)
    return dataset, hashlib.sha256(raw).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:11439")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--section", choices=("correction", "conversation", "all"), default="all")
    parser.add_argument("--limit", type=int, help="Maximum cases per selected section (smoke test).")
    parser.add_argument("--correction-tokens", type=int, default=512, help="Use a fresh output for a 1024-token rerun if truncated.")
    args = parser.parse_args(argv)
    if args.timeout <= 0 or (args.limit is not None and args.limit <= 0) or args.correction_tokens <= 0:
        parser.error("timeout, limit, and correction-tokens must be positive")
    dataset, dataset_hash = load_dataset(args.dataset)
    prompts = app_prompts()
    config = {
        "runner_version": RUNNER_VERSION, "model": args.model,
        "base_url": args.base_url.rstrip("/"), "dataset_sha256": dataset_hash,
        "dataset_version": dataset["version"], "prompts": prompts,
        "section": args.section, "limit_per_section": args.limit, "timeout_seconds": args.timeout,
        "think": False, "options": {"temperature": 0, "seed": 42, "num_ctx": 4096},
        "correction_num_predict": args.correction_tokens, "conversation_num_predict": 256,
        "correction_format": prompts["grader_schema"], "keep_alive": "10m",
    }
    if args.output.exists():
        document = json.loads(args.output.read_text(encoding="utf-8"))
        if document.get("config") != config:
            parser.error("Output belongs to a different configuration; choose a new --output path.")
    else:
        document = {"created_at": utc_now(), "config": config, "dataset_path": str(args.dataset.resolve()),
                    "dataset_provenance": dataset.get("provenance"), "warmups": [], "results": []}
    selected = [(section, case) for section in ("correction", "conversation")
                if args.section in (section, "all")
                for case in dataset[f"{section}_cases"][:args.limit]]
    completed = {(result["section"], result["case_id"]) for result in document["results"]}
    pending = [(section, case) for section, case in selected if (section, case["id"]) not in completed]
    if not pending:
        print(json.dumps(document.get("summary", summarize(document["results"])), ensure_ascii=True, indent=2))
        return 0
    warmup_payload = {"model": args.model, "messages": [{"role": "user", "content": "こんにちは"}],
                      "stream": False, "think": False, "keep_alive": config["keep_alive"],
                      "options": {**config["options"], "num_predict": 1}}
    warmup = post_json(args.base_url, "/api/chat", warmup_payload, args.timeout)
    response_content(warmup)
    document["warmups"].append(warmup)
    document["updated_at"] = utc_now()
    save_output(args.output, document)
    if warmup["error"]:
        print(f"Warmup failed: {warmup['error']}. Saved diagnostics to {args.output}")
        return 2
    print(f"Warmup: {warmup['wall_seconds']:.2f}s; {len(pending)} pending cases", flush=True)
    for section, case in pending:
        payload = {"model": args.model, "messages": build_messages(section, case, prompts),
                   "stream": False, "think": False, "keep_alive": config["keep_alive"],
                   "options": {**config["options"], "num_predict": config[f"{section}_num_predict"]}}
        if section == "correction":
            payload["format"] = config["correction_format"]
        request_result = post_json(args.base_url, "/api/chat", payload, args.timeout)
        content = response_content(request_result)
        score = score_correction(case, content) if section == "correction" else describe_conversation(content)
        document["results"].append({"section": section, "case_id": case["id"], "case": case,
                                    "request_result": request_result, "content": content, "score": score})
        document["summary"] = summarize(document["results"])
        document["updated_at"] = utc_now()
        save_output(args.output, document)
        status = request_result["error"] or ("PASS" if score.get("strict_pass") else "REVIEW")
        print(f"[{len(document['results']):02d}/{len(selected):02d}] {section}/{case['id']}: "
              f"{status} ({request_result['wall_seconds']:.2f}s)", flush=True)
    print(json.dumps(document["summary"], ensure_ascii=True, indent=2))
    return 2 if document["summary"]["request_failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
