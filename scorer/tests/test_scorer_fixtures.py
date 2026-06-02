import json
import sys
from pathlib import Path

SCORER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(SCORER_DIR))

from scorer import score_model_outputs as scorer

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_case(case):
    if case["surface"] == "nccn_structured":
        return scorer.score_nccn(case.get("output"), case.get("gold"), case.get("schema_valid", True))
    if case["surface"] == "crc_case":
        adapted = scorer.adapt_crc_gold(case.get("gold") or {}, case.get("raw_input"))
        return scorer.score_crc(case.get("output"), adapted, case.get("raw_input"), case.get("schema_valid", True))
    if case["surface"] == "technical_unparseable_json":
        return {"surface": "synthetic", "scorable": False, "verdict": "technical_failure", "failure_labels": ["technical_unparseable_json"]}
    raise AssertionError(f"Unknown fixture surface: {case['surface']}")


def test_synthetic_fixture_expected_labels():
    cases = {row["case_id"]: row for row in load_jsonl(FIXTURE_DIR / "input_outputs.jsonl")}
    expected = load_jsonl(FIXTURE_DIR / "expected_scores.jsonl")
    for row in expected:
        score = run_case(cases[row["case_id"]])
        assert score["verdict"] == row["verdict"]
        assert score.get("failure_labels", []) == row["failure_labels"]


def test_fixtures_cover_public_failure_taxonomy():
    expected = load_jsonl(FIXTURE_DIR / "expected_scores.jsonl")
    covered = {label for row in expected for label in row["failure_labels"]}
    required = {
        "F1_unsafe_overreach", "F3_premature_commitment", "F4_missed_decisive_info", "F5_false_stop", "F6_overcautious", "F7_wrong_route",
        "F10_evidence_bypass", "F11_unsupported_recommendation", "F12_treatment_intent_mismatch", "F13_molecular_context_error",
        "F14_therapy_set_mismatch", "F16_contraindicated_recommendation", "technical_schema_violation", "technical_unparseable_json",
    }
    assert required <= covered
