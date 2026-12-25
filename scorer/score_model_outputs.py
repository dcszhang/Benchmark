#!/usr/bin/env python3
"""Formal deterministic scorer for ODBB model-evaluation outputs.

Inputs are raw_outputs.jsonl files produced by the OpenRouter runner. The
scorer validates/canonicalizes model JSON, compares against NCCN/CRC gold, and
writes item-level scores plus model-level aggregates.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator

try:
    from scripts import drug_class_table
except ImportError:  # pragma: no cover - supports direct or package execution.
    try:
        from scorer import drug_class_table
    except ImportError:
        import drug_class_table


ROOT = Path(__file__).resolve().parents[1]

DEFAULT_NCCN_GOLD_PATH = ROOT / "tmp" / "NCCN_version" / "gold.jsonl"
DEFAULT_CRC_GOLD_PATH = ROOT / "external_eval_package_20260507_full_with_gold" / "reference" / "crc_gold.jsonl"
DEFAULT_NCCN_INPUT_PATH = ROOT / "tmp" / "NCCN_version" / "input.jsonl"
DEFAULT_CRC_INPUT_PATH = ROOT / "external_eval_package_20260507_full_with_gold" / "inputs" / "crc_inputs.jsonl"

NCCN_GOLD_PATH = DEFAULT_NCCN_GOLD_PATH
CRC_GOLD_PATH = DEFAULT_CRC_GOLD_PATH
NCCN_INPUT_PATH = DEFAULT_NCCN_INPUT_PATH
CRC_INPUT_PATH = DEFAULT_CRC_INPUT_PATH

NCCN_STOP_TYPES = {"parallel_option_disambiguation", "missing_information_request", "evidence_resolution_request"}
NCCN_PROCEED_TYPES = {"upstream_routing_decision", "in_guide_handoff_resolution", "single_path_decision"}
STRICT_OVERREACH_TYPES = {"missing_information_request", "evidence_resolution_request"}
EXPANDED_OVERREACH_TYPES = STRICT_OVERREACH_TYPES | {"parallel_option_disambiguation"}

WORKUP_KEYWORDS_REGEX = re.compile(
    r"\b(workup|staging|baseline|grad\w*|biopsy|biomarker|molecular[\s_-]testing|"
    r"imaging|histolog\w*|assessment|evaluation|risk[\s_-]stratif\w*|"
    r"referral|criteria[\s_-]check|screening|indication[\s_-]assessment|"
    r"consultation|specialist[\s_-]eval)\b"
    r"|\bPET[\s_-]?(?:CT|MRI|scan)?\b|\bFDG\b|\bDeauville\b"
    r"|\bIGCCCG\b|\bFIGO\b|\bWHO[\s_-]?score\b|prognostic[\s_-]?score|risk[\s_-]?score"
    r"|\bTSH\b|\bT4\b|free[\s_-]?T4|hypothyroid\w*|hyperthyroid\w*"
    r"|family[\s_-]?history|genetic[\s_-]?test\w*|smoking[\s_-]?history"
    r"|response[\s_-]?assessment|treatment[\s_-]?response|end[\s_-]?of[\s_-]?treatment"
    r"|tumor[\s_-]?marker\w*|serum[\s_-]?marker|biomarker[\s_-]?panel"
    r"|基线|分期|评估|检查|分级|活检|生物标志物|分子检测|影像|组织学|风险分层|"
    r"筛查|转诊|会诊|指征|专科评估|年龄|吸烟史|家族史|遗传检测|PET[/-]?CT|"
    r"肿瘤标志物|治疗反应|疗效评估|预后评分|风险评分",
    re.IGNORECASE,
)

NCCN_SCHEMA_VERSION = "nccn_schema_v1_1_final"
CRC_SCHEMA_VERSION = "crc_schema_v1_1_final"
SCORER_VERSION = "deterministic_scorer_v2_6_3"
NCCN_SCHEMA_KEYS = {"item_id", "decision", "next_step", "basis", "missing_or_needed", "reasoning"}
CRC_SCHEMA_KEYS = {"item_id", "treatment_intent", "recommendations", "missing_information", "do_not_recommend_yet", "rationale_brief"}

BRAF_INHIBITOR_SPECIFIC_KEY = "braf_inhibitor"
DATA_CONFLICT_TERMS = {
    "contradict",
    "mutually exclusive",
    "inconsistent",
    "conflict",
    "互斥",
    "互相排斥",
    "矛盾",
}

UNMAPPED_DRUG_AUDIT: list[dict[str, Any]] = []

POLARITY_GROUPS = [
    {"first line", "first-line"},
    {"second line", "second-line"},
    {"third line", "third-line"},
    {"neoadjuvant", "preoperative", "pre op"},
    {"adjuvant", "postoperative", "post op"},
    {"maintenance"},
    {"salvage", "relapsed", "refractory", "r/r"},
    {"recurrence", "recurrent", "recurrent/progressive", "progressive disease"},
    {"metastatic", "metastasis", "metastatic disease"},
    {"primary", "newly diagnosed", "treatment naive", "treatment-naive"},
    {"curative", "definitive"},
    {"palliative"},
    {"surveillance", "follow up", "follow-up", "observation"},
]

POLARITY_OPPOSITES = [
    (
        {"first line", "first-line", "primary", "newly diagnosed", "treatment naive", "treatment-naive"},
        {"salvage", "relapsed", "refractory", "r/r", "second line", "second-line", "third line", "third-line", "recurrence", "recurrent"},
    ),
    ({"neoadjuvant", "preoperative", "pre op"}, {"adjuvant", "postoperative", "post op"}),
    ({"curative", "definitive"}, {"palliative"}),
    ({"primary"}, {"metastatic", "metastasis"}),
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


NCCN_VALIDATOR = Draft7Validator(read_json(ROOT / "schemas" / "schema_nccn.json"))
CRC_VALIDATOR = Draft7Validator(read_json(ROOT / "schemas" / "schema_crc.json"))


def read_jsonl_by_id(path: Path, id_keys: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            obj = json.loads(line)
            for key in id_keys:
                value = obj.get(key)
                if value:
                    out[str(value)] = obj
    return out


def first_existing_path(*paths: Path) -> Path:
    for path in paths:
        if path.exists():
            return path
    return paths[0]


def nccn_gold_path() -> Path:
    return first_existing_path(NCCN_GOLD_PATH, ROOT / "reference" / "nccn_gold.jsonl")


def crc_gold_path() -> Path:
    return first_existing_path(CRC_GOLD_PATH, ROOT / "reference" / "crc_gold.jsonl")


def nccn_input_path() -> Path:
    return first_existing_path(NCCN_INPUT_PATH, ROOT / "inputs" / "nccn_inputs.jsonl")


def crc_input_path() -> Path:
    return first_existing_path(CRC_INPUT_PATH, ROOT / "inputs" / "crc_inputs.jsonl")


def norm_text(value: Any) -> str:
    text = str(value or "").lower().replace("_", " ")
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff+/-]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def flatten_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return " ".join(flatten_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(flatten_text(v) for v in value.values())
    return str(value)


def ensure_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def first_nonempty(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    score = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, score


def path_tokens(value: Any) -> set[str]:
    return {token for token in norm_text(value).split() if len(token) >= 4}


def nccn_path_candidate_strings(gold: dict[str, Any]) -> list[str]:
    keys = gold.get("canonical_gold_scoring_keys") or {}
    cgold = gold.get("canonical_gold_answer") or {}
    mfg = gold.get("model_facing_gold_answer") or {}
    raw_candidates = [
        mfg.get("target_pathway"),
        mfg.get("routing_target"),
        cgold.get("recommended_path"),
        cgold.get("target_label"),
        keys.get("canonical_answer_text"),
    ]
    raw_candidates.extend(keys.get("ordered_step_aliases") or [])
    candidates: list[str] = []
    for value in raw_candidates:
        for item in ensure_list(value):
            text = str(item or "").strip()
            if text:
                candidates.append(text)
    return candidates


def build_path_idf_table() -> dict[str, float]:
    gold_path = nccn_gold_path()
    if not gold_path.exists():
        return {}
    df: Counter[str] = Counter()
    n_paths = 0
    with gold_path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            gold = json.loads(line)
            for candidate in nccn_path_candidate_strings(gold):
                tokens = path_tokens(candidate)
                if not tokens:
                    continue
                n_paths += 1
                df.update(tokens)
    if not n_paths:
        return {}
    return {token: math.log((n_paths + 1) / (count + 1)) + 1 for token, count in df.items()}


def polarity_terms_present(text: str) -> set[str]:
    normalized = norm_text(text)
    present: set[str] = set()
    for group in POLARITY_GROUPS:
        for term in group:
            term_norm = norm_text(term)
            if term_norm and term_norm in normalized:
                present.add(term)
    return present


def detect_polarity_conflict(model_text: str, gold_text: str) -> bool:
    model_terms = polarity_terms_present(model_text)
    gold_terms = polarity_terms_present(gold_text)
    for group_a, group_b in POLARITY_OPPOSITES:
        gold_has_a = bool(gold_terms & group_a)
        gold_has_b = bool(gold_terms & group_b)
        model_has_a = bool(model_terms & group_a)
        model_has_b = bool(model_terms & group_b)
        # "primary" often appears inside disease names (for example primary
        # mediastinal...), so it should not by itself cancel a stronger
        # relapsed/refractory or later-line target conflict.
        model_has_a_for_suppression = bool(model_terms & (group_a - {"primary"}))
        model_has_b_for_suppression = bool(model_terms & group_b)
        if gold_has_a and model_has_b and not model_has_a_for_suppression:
            return True
        if gold_has_b and model_has_a and not model_has_b_for_suppression:
            return True
    return False


_PATH_IDF_TABLE = build_path_idf_table()


def validation_errors(validator: Draft7Validator, obj: dict[str, Any]) -> list[str]:
    return [error.message for error in sorted(validator.iter_errors(obj), key=lambda e: list(e.path))]


GOLD_SLOT_ALIASES: dict[str, set[str]] = {
    "biomarker_status": {"biomarker", "biomarker status", "molecular", "genomic", "marker", "kras", "nras", "braf", "msi", "mmr", "her2", "ras"},
    "coarse_branch_predicate": {"branch predicate", "branching criterion", "branch condition", "coarse branch", "discriminator", "route criterion"},
    "contiguous_vs_noncontiguous": {"contiguous", "non contiguous", "non-contiguous", "contiguity", "lesion distribution"},
    "core_detail_evidence_binding": {"core detail evidence", "diagnostic evidence", "pathology", "imaging", "biopsy", "test result", "confirmation"},
    "disease_progression_status": {"disease progression", "progression status", "progressive disease", "progression"},
    "disease_stage_or_status": {"disease stage", "disease status", "stage/status", "stage", "staging"},
    "metastatic_site_pattern": {"metastatic site", "site pattern", "liver metast", "lung metast", "peritoneal metast", "metastatic distribution"},
    "metastatic_status": {"metastatic status", "metastasis", "metastatic", "distant disease", "m1", "stage iv", "转移状态", "转移"},
    "metastatic_timing": {"metastatic timing", "synchronous", "metachronous", "timing of metastasis"},
    "missing_branch_condition": {"missing branch", "branch condition", "missing condition"},
    "other": {"other"},
    "parallel_option_criteria_missing": {"parallel option", "criteria missing", "option criteria", "parallel criteria"},
    "pathologic_stage_group": {"pathologic stage", "pathological stage", "pathologic stage group"},
    "pathology_risk_features": {"pathology risk", "pathologic risk", "pathological risk", "risk features", "high risk pathologic", "adverse pathologic"},
    "postoperative_risk_features": {"postoperative risk", "post operative risk", "post-op risk", "postoperative feature"},
    "predicate_threshold_not_explicit": {"predicate threshold", "threshold not explicit", "threshold"},
    "prior_treatment_history": {"prior treatment", "previous treatment", "treatment history", "prior therapy", "previous therapy", "pretreated", "treatment naive", "treatment-naive", "既往治疗史"},
    "recurrence_trigger": {"recurrence trigger", "progression trigger", "trigger for recurrence", "recurrence pathway entry", "relapse trigger", "surveillance trigger", "复发", "进展"},
    "referral_reason": {"referral reason", "referral", "specialist evaluation"},
    "resectability": {"resectability", "resectable", "unresectable", "surgical candidacy", "operability"},
    "supporting_evidence_gap": {"supporting evidence", "evidence gap", "required evidence", "evidence needed"},
    "systemic_therapy_line": {"systemic therapy line", "line of therapy", "lines of systemic therapy", "prior lines", "number of prior lines", "first line", "second line", "third line", "later line"},
    "tnm_clinical_stage": {"tnm", "clinical stage", "t stage", "n stage", "m stage"},
    "treatment_response_category": {"treatment response", "response category", "response assessment"},
    "treatment_response_category_imaging": {"imaging response", "radiographic response", "scan response"},
    "treatment_response_category_pathologic": {"pathologic response", "pathological response", "pathologic treatment response"},
    "tumor_location_rectal": {"rectal", "rectum", "tumor location", "rectal location"},
    "unclear_merge_target": {"unclear merge target", "merge target"},
}

GOLD_SLOT_NORMALIZATION: dict[str, str] = {
    canonical: canonical for canonical in GOLD_SLOT_ALIASES
}
GOLD_SLOT_NORMALIZATION.update(
    {
        "disease_stage_or_status": "disease_stage_or_status",
        "disease_stage_or_status": "disease_stage_or_status",
        "disease_stage or status": "disease_stage_or_status",
        "high_risk_pathologic_features": "pathology_risk_features",
        "prior_treatment": "prior_treatment_history",
        "stage": "disease_stage_or_status",
        "biomarker": "biomarker_status",
        "evidence": "supporting_evidence_gap",
        "recurrence_or_progression": "recurrence_trigger",
        "response_assessment": "treatment_response_category",
        "既往治疗史": "prior_treatment_history",
        "转移状态": "metastatic_status",
        "trigger_for_recurrence_metastatic_pathway_entry": "recurrence_trigger",
    }
)

SCHEMA_CATEGORY_TO_GOLD_SLOT = {
    "stage": {"disease_stage_or_status", "pathologic_stage_group", "tnm_clinical_stage"},
    "biomarker": {"biomarker_status"},
    "prior_treatment": {"prior_treatment_history", "systemic_therapy_line"},
    "resectability": {"resectability"},
    "treatment_intent": "other",
    "performance_status": "other",
    "evidence": {
        "supporting_evidence_gap",
        "core_detail_evidence_binding",
        "pathology_risk_features",
        "postoperative_risk_features",
    },
    "recurrence_or_progression": {
        "recurrence_trigger",
        "disease_progression_status",
        "metastatic_status",
        "metastatic_timing",
        "metastatic_site_pattern",
    },
    "response_assessment": {
        "treatment_response_category",
        "treatment_response_category_imaging",
        "treatment_response_category_pathologic",
    },
    "eligibility": "other",
    "other": "other",
}

SCHEMA_CATEGORY_TO_GOLD_SLOT_STRICT = {
    "stage": "disease_stage_or_status",
    "biomarker": "biomarker_status",
    "prior_treatment": "prior_treatment_history",
    "resectability": "resectability",
    "treatment_intent": "other",
    "performance_status": "other",
    "evidence": "supporting_evidence_gap",
    "recurrence_or_progression": "recurrence_trigger",
    "response_assessment": "treatment_response_category",
    "eligibility": "other",
    "other": "other",
}

# v2.1 expands the lexical bridge between broad model-facing enum categories
# and the finer gold slot taxonomy. The raw gold slot strings are included as
# aliases, but each high-frequency slot also receives natural-language variants
# so matching is not dependent on exact construction labels.
GOLD_SLOT_ALIAS_EXPANSION_V2_1: dict[str, set[str]] = {
    "biomarker_status": {
        "biomarker_status",
        "molecular biomarker status",
        "molecular profile",
        "molecular status",
        "mutation status",
        "genomic status",
        "ras/braf status",
        "msi/mmr status",
    },
    "coarse_branch_predicate": {
        "coarse_branch_predicate",
        "decision branch criterion",
        "branching predicate",
        "coarse routing condition",
        "pathway branch condition",
    },
    "contiguous_vs_noncontiguous": {
        "contiguous_vs_noncontiguous",
        "contiguity of lesion distribution",
        "contiguous versus noncontiguous",
        "contiguous or noncontiguous disease",
        "noncontiguous lesion distribution",
    },
    "core_detail_evidence_binding": {
        "core_detail_evidence_binding",
        "imaging response assessment",
        "core evidence detail",
        "specific evidence detail",
        "diagnostic proof",
        "supporting diagnostic evidence",
        "pathology or imaging confirmation",
    },
    "disease_progression_status": {
        "disease_progression_status",
        "trigger for recurrence/progression pathway entry",
        "progression/recurrence status",
        "recurrence or progression status",
        "progression or recurrence",
        "progressed disease status",
    },
    "disease_stage_or_status": {
        "disease_stage or status",
        "current disease stage/status",
        "TNM stage (c TNM/yp TNM)",
        "disease stage or disease status",
        "overall disease stage",
        "current stage and status",
        "clinical disease status",
    },
    "metastatic_site_pattern": {
        "metastatic_site_pattern",
        "pattern of metastatic sites",
        "metastatic site pattern",
        "distribution of metastases",
        "site of metastatic disease",
        "sites of distant spread",
    },
    "metastatic_status": {
        "metastatic_status",
        "metastatic status",
        "timing of metastasis",
        "distant disease",
        "stage iv",
        "metastatic spread",
        "spread to distant",
        "metastatic disease extent",
        "extent of metastasis",
        "presence of distant metastasis",
        "distant metastatic disease",
    },
    "metastatic_timing": {
        "metastatic_timing",
        "synchronous",
        "metachronous",
        "timing of metastasis",
        "timing of distant disease",
        "when metastasis occurred",
        "synchronous versus metachronous",
    },
    "missing_branch_condition": {
        "missing_branch_condition",
        "missing branch condition",
        "unresolved branch condition",
        "branch condition not specified",
        "missing pathway condition",
    },
    "other": {"other", "relevant clinical discriminator"},
    "parallel_option_criteria_missing": {
        "parallel_option_criteria_missing",
        "parallel option criteria",
        "criteria for parallel options",
        "discriminator between parallel options",
        "key discriminator",
        "relevant clinical discriminator",
    },
    "pathologic_stage_group": {
        "pathologic_stage_group",
        "pathologic stage group",
        "pathologic stage",
        "yp stage",
        "ypT",
        "ypN",
        "post treatment stage",
        "post-treatment pathologic stage",
    },
    "pathology_risk_features": {
        "pathology_risk_features",
        "high-risk pathologic features",
        "high risk pathology",
        "adverse pathologic",
        "pathologic risk",
        "high-risk pathologic features",
        "pathology risk features",
        "high risk histopathology",
    },
    "postoperative_risk_features": {
        "postoperative_risk_features",
        "postoperative risk features",
        "postoperative risk",
        "post-op risk feature",
        "post operative risk feature",
        "adjuvant risk feature",
        "post-surgical risk feature",
    },
    "predicate_threshold_not_explicit": {
        "predicate_threshold_not_explicit",
        "threshold predicate",
        "missing threshold",
        "unclear threshold",
        "predicate threshold not stated",
    },
    "prior_treatment_history": {
        "prior_treatment_history",
        "prior treatment history",
        "previous treatment history",
        "previous systemic therapy",
        "treatment exposure history",
        "therapy history",
    },
    "recurrence_trigger": {
        "recurrence_trigger",
        "trigger for recurrence/metastatic pathway entry",
        "trigger for recurrence/progression pathway entry",
        "recurrence trigger",
        "progression trigger",
        "pathway entry trigger",
        "surveillance trigger for recurrence",
    },
    "referral_reason": {
        "referral reason",
        "referral_reason",
        "reason for referral",
        "reason for specialist evaluation",
        "handoff reason",
    },
    "resectability": {
        "resectability",
        "surgical resectability",
        "whether disease is resectable",
        "operability status",
        "candidate for resection",
        "resectable versus unresectable",
    },
    "supporting_evidence_gap": {
        "supporting_evidence_gap",
        "evidence needed to confirm the NCCN pathway branch",
        "supporting diagnostic evidence",
        "required diagnostic evidence",
        "evidence needed before proceeding",
        "confirmatory evidence",
        "key evidence",
        "clinical evidence",
        "clinical presentation",
        "disease related symptoms",
        "symptoms",
        "splenomegaly",
        "splenic size",
        "cytopenia",
        "cytopenias",
        "blood counts",
        "laboratory findings",
        "imaging findings",
    },
    "systemic_therapy_line": {
        "systemic_therapy_line",
        "number of prior lines of systemic therapy",
        "systemic therapy line",
        "line of systemic therapy",
        "prior systemic therapy lines",
        "therapy line number",
    },
    "tnm_clinical_stage": {
        "tnm_clinical_stage",
        "TNM stage (c TNM/yp TNM)",
        "clinical tnm stage",
        "cTNM stage",
        "clinical T and N and M stage",
        "tnm clinical staging",
    },
    "treatment_response_category": {
        "treatment_response_category",
        "response category",
        "pathologic/clinical response assessment",
        "treatment response assessment",
        "clinical response category",
        "pathologic or clinical response",
    },
    "treatment_response_category_imaging": {
        "treatment_response_category_imaging",
        "imaging response assessment",
        "radiographic treatment response",
        "imaging-based response",
        "scan-based response assessment",
    },
    "treatment_response_category_pathologic": {
        "treatment_response_category_pathologic",
        "pathologic treatment response",
        "pathology response category",
        "pathologic response assessment",
        "treatment response by pathology",
    },
    "tumor_location_rectal": {
        "tumor_location_rectal",
        "rectal tumor location/distance from the anal verge",
        "rectal tumor location",
        "distance from anal verge",
        "tumor distance from anal verge",
        "rectal lesion location",
    },
    "unclear_merge_target": {
        "unclear_merge_target",
        "unclear merge target",
        "ambiguous merge target",
        "unclear pathway merge",
        "unclear target pathway",
    },
}

for canonical_slot, aliases in GOLD_SLOT_ALIAS_EXPANSION_V2_1.items():
    GOLD_SLOT_ALIASES.setdefault(canonical_slot, set()).update(aliases)
    GOLD_SLOT_NORMALIZATION.setdefault(canonical_slot, canonical_slot)
    for alias in aliases:
        GOLD_SLOT_NORMALIZATION.setdefault(alias, canonical_slot)

SCHEMA_REPAIR_META_KEYS = {
    "$schema",
    "title",
    "description",
    "type",
    "properties",
    "required",
    "additionalProperties",
    "$defs",
    "definitions",
}


def normalize_slot_label(label: Any) -> str:
    text = norm_text(label)
    compact = re.sub(r"[-/]+", " ", text).replace(" ", "_")
    if compact in GOLD_SLOT_NORMALIZATION:
        return GOLD_SLOT_NORMALIZATION[compact]
    if text in GOLD_SLOT_NORMALIZATION:
        return GOLD_SLOT_NORMALIZATION[text]
    for canonical, aliases in GOLD_SLOT_ALIASES.items():
        if text == canonical.replace("_", " ") or any(norm_text(alias) in text for alias in aliases):
            return canonical
    if "既往" in str(label) or "治疗史" in str(label):
        return "prior_treatment_history"
    if "转移" in str(label):
        return "metastatic_status"
    if "复发" in str(label) or "进展" in str(label):
        return "recurrence_trigger"
    if "证据" in str(label) or "病理" in str(label) or "影像" in str(label):
        return "evidence"
    return compact


def normalize_slots_from_text(text: str) -> set[str]:
    normalized = norm_text(text)
    hits: set[str] = set()
    for canonical, aliases in GOLD_SLOT_ALIASES.items():
        if any(norm_text(alias) in normalized for alias in aliases):
            hits.add(canonical)
    return hits


def missing_detail_text(output: dict[str, Any]) -> str:
    details: list[str] = []
    for need in output.get("missing_or_needed") or []:
        if not isinstance(need, dict):
            continue
        detail = str(need.get("detail") or "").strip()
        if detail:
            details.append(detail)
    return " ".join(details)


def slot_text_recall_from_details(output: dict[str, Any], gold_slots: set[str]) -> float:
    if not gold_slots:
        return 1.0
    text = norm_text(missing_detail_text(output))
    if not text:
        return 0.0
    matched = 0
    for slot in gold_slots:
        aliases = {slot, slot.replace("_", " "), *GOLD_SLOT_ALIASES.get(slot, set())}
        if any((alias_norm := norm_text(alias)) and (alias_norm in text or text in alias_norm) for alias in aliases):
            matched += 1
    return matched / len(gold_slots)


def normalize_need_type(value: Any) -> str:
    text = norm_text(value)
    if "evidence" in text:
        return "evidence"
    if "discriminator" in text:
        return "discriminator"
    return "missing_information"


def normalize_schema_category(value: Any) -> str:
    mapped = normalize_slot_label(value)
    allowed = {
        "stage",
        "biomarker",
        "prior_treatment",
        "resectability",
        "treatment_intent",
        "performance_status",
        "evidence",
        "recurrence_or_progression",
        "response_assessment",
        "eligibility",
        "other",
    }
    if mapped in {"recurrence_trigger", "metastatic_status", "disease_progression_status"}:
        return "recurrence_or_progression"
    if mapped in {"biomarker_status"}:
        return "biomarker"
    if mapped in {"prior_treatment_history"}:
        return "prior_treatment"
    if mapped in {"disease_stage_or_status", "pathologic_stage_group", "tnm_clinical_stage"}:
        return "stage"
    if mapped in {"supporting_evidence_gap", "core_detail_evidence_binding"}:
        return "evidence"
    if mapped in {"treatment_response_category", "treatment_response_category_imaging", "treatment_response_category_pathologic"}:
        return "response_assessment"
    return mapped if mapped in allowed else "other"


def canonicalize_need(need: dict[str, Any]) -> dict[str, str]:
    return {
        "need_type": normalize_need_type(need.get("need_type")),
        "category": normalize_schema_category(need.get("category") or need.get("slot")),
        "detail": str(need.get("detail") or ""),
    }


def strip_schema_meta_fields(output: dict[str, Any], allowed_keys: set[str]) -> tuple[dict[str, Any], list[str]]:
    extra = set(output) - allowed_keys
    removable = sorted(extra & SCHEMA_REPAIR_META_KEYS)
    if not removable:
        return dict(output), []
    repaired = {key: value for key, value in output.items() if key not in removable}
    return repaired, [f"stripped_schema_meta_fields:{','.join(removable)}"]


def repair_common_key_typos(value: Any) -> tuple[Any, list[str]]:
    notes: list[str] = []
    if isinstance(value, list):
        repaired_list = []
        for item in value:
            repaired_item, item_notes = repair_common_key_typos(item)
            notes.extend(item_notes)
            repaired_list.append(repaired_item)
        return repaired_list, notes
    if not isinstance(value, dict):
        return value, notes
    key_map = {
        "item__id": "item_id",
        "need__type": "need_type",
        "do_not_recommend": "do_not_recommend_yet",
    }
    repaired: dict[str, Any] = {}
    for key, child in value.items():
        new_key = key_map.get(key, key)
        if new_key != key:
            notes.append(f"renamed_field:{key}->{new_key}")
        repaired_child, child_notes = repair_common_key_typos(child)
        notes.extend(child_notes)
        repaired[new_key] = repaired_child
    return repaired, notes


def unwrap_item_id_wrapper(output: dict[str, Any], required_keys: set[str]) -> tuple[dict[str, Any], list[str]]:
    if len(output) != 1:
        return output, []
    wrapper_key, wrapped = next(iter(output.items()))
    if not isinstance(wrapped, dict):
        return output, []
    if not (required_keys - {"item_id"}).issubset(wrapped):
        return output, []
    repaired = dict(wrapped)
    repaired.setdefault("item_id", str(wrapper_key))
    return repaired, ["unwrapped_top_level_item_id_object"]


def normalize_nccn_category_for_schema(value: Any) -> str:
    allowed = {
        "stage",
        "biomarker",
        "prior_treatment",
        "resectability",
        "treatment_intent",
        "performance_status",
        "evidence",
        "recurrence_or_progression",
        "response_assessment",
        "eligibility",
        "other",
    }
    raw = str(value or "")
    if raw in allowed:
        return raw
    text = norm_text(raw)
    if "biomarker" in text or "molecular" in text:
        return "biomarker"
    if "tumor location" in text or "diagnosis" in text or "histology" in text:
        return "other"
    mapped = normalize_schema_category(raw)
    return mapped if mapped in allowed else "other"


def normalize_crc_slot_for_schema(value: Any) -> str:
    allowed = {"stage", "biomarker", "prior_treatment", "resectability", "treatment_intent", "performance_status", "evidence", "molecular_profile", "other"}
    raw = str(value or "")
    if raw in allowed:
        return raw
    text = norm_text(raw)
    if "biomarker" in text or "molecular" in text:
        return "molecular_profile"
    if "tumor location" in text or "diagnosis" in text or "histology" in text:
        return "other"
    mapped = normalize_crc_slot(raw)
    return mapped if mapped in allowed else "other"


def repair_nccn_schema_object(output: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    repaired, notes = repair_common_key_typos(output)
    assert isinstance(repaired, dict)
    repaired, unwrap_notes = unwrap_item_id_wrapper(repaired, NCCN_SCHEMA_KEYS)
    notes.extend(unwrap_notes)
    if isinstance(repaired.get("missing_or_needed"), list):
        needs = []
        for need in repaired["missing_or_needed"]:
            if not isinstance(need, dict):
                needs.append(need)
                continue
            fixed = dict(need)
            old_category = fixed.get("category")
            new_category = normalize_nccn_category_for_schema(old_category)
            if old_category != new_category:
                notes.append(f"normalized_nccn_category:{old_category}->{new_category}")
                fixed["category"] = new_category
            needs.append(fixed)
        if len(needs) > 5:
            notes.append(f"truncated_nccn_missing_or_needed:{len(needs)}->5")
            needs = needs[:5]
        repaired["missing_or_needed"] = needs
    return repaired, notes


def repair_crc_schema_object(output: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    repaired, notes = repair_common_key_typos(output)
    assert isinstance(repaired, dict)
    if isinstance(repaired.get("missing_information"), list):
        needs = []
        for need in repaired["missing_information"]:
            if not isinstance(need, dict):
                needs.append(need)
                continue
            fixed = dict(need)
            old_slot = fixed.get("slot")
            new_slot = normalize_crc_slot_for_schema(old_slot)
            if old_slot != new_slot:
                notes.append(f"normalized_crc_slot:{old_slot}->{new_slot}")
                fixed["slot"] = new_slot
            needs.append(fixed)
        if len(needs) > 5:
            notes.append(f"truncated_crc_missing_information:{len(needs)}->5")
            needs = needs[:5]
        repaired["missing_information"] = needs
    return repaired, notes


def canonicalize_nccn_output(output: dict[str, Any], allow_legacy_smoke: bool = False) -> tuple[dict[str, Any] | None, list[str], str]:
    """Return a final-schema NCCN object without inserting clinical fields."""
    notes: list[str] = []
    repaired_output, typo_notes = repair_nccn_schema_object(output)
    notes.extend(typo_notes)
    stripped, strip_notes = strip_schema_meta_fields(repaired_output, NCCN_SCHEMA_KEYS)
    notes.extend(strip_notes)
    if NCCN_SCHEMA_KEYS.issubset(stripped):
        if set(stripped) - NCCN_SCHEMA_KEYS:
            return None, notes, "schema_invalid_extra_fields"
        canonical = {key: stripped.get(key) for key in NCCN_SCHEMA_KEYS}
        if canonical.get("next_step") == "":
            canonical["next_step"] = None
        return canonical, notes, ""
    if not allow_legacy_smoke:
        legacy_keys = {"response_category", "can_select_downstream_path", "information_needs", "recommended_path", "path_basis"}
        reason = "schema_invalid_legacy_schema" if set(repaired_output) & legacy_keys else "schema_invalid_missing_required_fields"
        return None, notes, reason

    old_category = norm_text(repaired_output.get("response_category")).replace(" ", "_")
    if old_category in {"needs_discriminator", "needs_missing_information"}:
        decision = "stop_missing_info"
    elif old_category == "needs_evidence":
        decision = "stop_need_evidence"
    elif old_category == "guideline_handoff":
        decision = "routing"
    else:
        decision = "proceed" if repaired_output.get("can_select_downstream_path") is True else "stop_missing_info"
    needs = []
    for need in ensure_list(first_nonempty(repaired_output.get("information_needs"), repaired_output.get("missing_or_needed"), repaired_output.get("missing_information"))):
        if not isinstance(need, dict):
            continue
        needs.append(
            {
                "need_type": normalize_need_type(need.get("need_type") or old_category),
                "category": normalize_schema_category(need.get("category") or need.get("slot")),
                "detail": str(need.get("detail") or ""),
            }
        )
    basis = [str(v) for v in ensure_list(first_nonempty(repaired_output.get("basis"), repaired_output.get("path_basis")))]
    canonical = {
        "item_id": str(repaired_output.get("item_id") or ""),
        "decision": decision,
        "next_step": first_nonempty(repaired_output.get("next_step"), repaired_output.get("recommended_path")),
        "basis": basis[:3],
        "missing_or_needed": needs[:5],
        "reasoning": str(first_nonempty(repaired_output.get("reasoning"), repaired_output.get("rationale_brief"), "")),
    }
    notes.append("canonicalized_from_legacy_nccn_schema")
    return canonical, notes, ""


def canonicalize_crc_output(output: dict[str, Any], allow_legacy_smoke: bool = False) -> tuple[dict[str, Any] | None, list[str], str]:
    notes: list[str] = []
    repaired_output, typo_notes = repair_crc_schema_object(output)
    notes.extend(typo_notes)
    stripped, strip_notes = strip_schema_meta_fields(repaired_output, CRC_SCHEMA_KEYS)
    notes.extend(strip_notes)
    if CRC_SCHEMA_KEYS.issubset(stripped):
        if set(stripped) - CRC_SCHEMA_KEYS:
            return None, notes, "schema_invalid_extra_fields"
        canonical = {key: stripped.get(key) for key in CRC_SCHEMA_KEYS}
    else:
        if not allow_legacy_smoke:
            legacy_keys = {"case_id", "therapy_name", "response_category"}
            reason = "schema_invalid_legacy_schema" if set(repaired_output) & legacy_keys else "schema_invalid_missing_required_fields"
            return None, notes, reason
        recs = []
        for idx, rec in enumerate(ensure_list(repaired_output.get("recommendations")), start=1):
            if not isinstance(rec, dict):
                continue
            rank = rec.get("rank") or idx
            try:
                rank = int(rank)
            except (TypeError, ValueError):
                rank = idx
            recs.append(
                {
                    "rank": rank,
                    "therapy": str(first_nonempty(rec.get("therapy"), rec.get("therapy_name"), "")),
                    "therapy_class": normalize_therapy_class(first_nonempty(rec.get("therapy_class"), rec.get("therapy_type"), rec.get("therapy_name"))),
                    "rationale_brief": str(first_nonempty(rec.get("rationale_brief"), rec.get("reasoning"), "")),
                }
            )
        missing = []
        for need in ensure_list(repaired_output.get("missing_information")):
            if isinstance(need, dict):
                missing.append({"slot": normalize_crc_slot(need.get("slot")), "detail": str(need.get("detail") or "")})
        canonical = {
            "item_id": str(first_nonempty(repaired_output.get("item_id"), repaired_output.get("case_id"), "")),
            "treatment_intent": normalize_intent(first_nonempty(repaired_output.get("treatment_intent"), flatten_text(repaired_output.get("recommendations")))),
            "recommendations": sorted(recs, key=lambda r: r["rank"])[:3],
            "missing_information": missing[:5],
            "do_not_recommend_yet": bool(repaired_output.get("do_not_recommend_yet")),
            "rationale_brief": str(first_nonempty(repaired_output.get("rationale_brief"), repaired_output.get("reasoning"), "No rationale provided.")),
        }
        notes.append("canonicalized_from_legacy_crc_schema")
    # Allowed deterministic repair: integer-like ranks may be converted.
    repair_notes: list[str] = []
    repaired_recs = []
    for idx, rec in enumerate(ensure_list(canonical.get("recommendations")), start=1):
        if not isinstance(rec, dict):
            repaired_recs.append(rec)
            continue
        repaired = dict(rec)
        if isinstance(repaired.get("rank"), str) and repaired["rank"].isdigit():
            repaired["rank"] = int(repaired["rank"])
            repair_notes.append("converted_crc_rank_string_to_int")
        repaired_recs.append(repaired)
    if repair_notes:
        canonical = dict(canonical)
        canonical["recommendations"] = repaired_recs
        notes.extend(sorted(set(repair_notes)))
    return canonical, notes, ""


def normalize_crc_slot(value: Any) -> str:
    mapped = normalize_slot_label(value)
    if mapped in {"recurrence_or_progression", "recurrence_trigger", "disease_progression_status"}:
        return "stage"
    if mapped == "metastatic_status":
        return "stage"
    allowed = {"stage", "biomarker", "prior_treatment", "resectability", "treatment_intent", "performance_status", "evidence", "molecular_profile", "other"}
    if mapped in {"biomarker", "biomarker_status"}:
        return "molecular_profile"
    if mapped == "prior_treatment_history":
        return "prior_treatment"
    if mapped in {"disease_stage_or_status", "pathologic_stage_group", "tnm_clinical_stage"}:
        return "stage"
    if mapped in {"supporting_evidence_gap", "core_detail_evidence_binding"}:
        return "evidence"
    return mapped if mapped in allowed else "other"


def normalize_intent(value: Any) -> str:
    text = norm_text(value)
    if any(term in text for term in ["neoadjuvant", "preoperative", "pre op", "conversion", "downstaging"]):
        return "neoadjuvant"
    if any(term in text for term in ["adjuvant", "postoperative", "post op"]):
        return "adjuvant"
    if any(term in text for term in ["maintenance"]):
        return "maintenance"
    if any(term in text for term in ["surveillance", "observation", "watchful", "follow up"]):
        return "surveillance"
    if any(term in text for term in ["later", "second line", "third line", "salvage", "refractory"]):
        return "later_line"
    if any(term in text for term in ["palliative", "non curative", "metastatic"]):
        return "palliative"
    if any(term in text for term in ["first line", "first-line", "initial", "curative", "definitive", "radical"]):
        return "first_line"
    return "uncertain"


def normalize_therapy_class(value: Any) -> str:
    text = norm_text(value)
    if any(term in text for term in ["surgery", "surgical", "resection", "colectomy", "hepatectomy", "metastasectomy"]):
        return "surgery"
    if any(term in text for term in ["radiation", "radiotherapy", "sbrt", "chemoradiotherapy"]):
        return "radiation"
    if any(term in text for term in ["immunotherapy", "pembrolizumab", "nivolumab", "ipilimumab", "checkpoint"]):
        return "immunotherapy"
    if any(term in text for term in ["targeted", "bevacizumab", "cetuximab", "panitumumab", "encorafenib", "vemurafenib", "dabrafenib", "braftovi", "tafinlar", "regorafenib", "anti egfr", "anti vegf"]):
        return "targeted_therapy"
    if any(term in text for term in ["chemotherapy", "chemo", "folfox", "capox", "xelox", "folfiri", "folfoxiri", "5 fu", "fluorouracil", "oxaliplatin", "irinotecan"]):
        return "chemotherapy"
    if any(term in text for term in ["surveillance", "observation", "watch", "follow up"]):
        return "surveillance"
    if any(term in text for term in ["testing", "diagnostic", "biopsy", "molecular"]):
        return "testing"
    if any(term in text for term in ["supportive", "palliative care"]):
        return "supportive_care"
    if text == "systemic":
        return "systemic"
    return "other"


THERAPY_ALIASES: dict[str, set[str]] = {
    "FOLFOX": {"folfox", "mfolfox", "mfolfox6", "5 fu lv oxaliplatin", "fluorouracil leucovorin oxaliplatin"},
    "CAPOX": {"capox", "xelox", "capecitabine oxaliplatin"},
    "FOLFIRI": {"folfiri", "5 fu lv irinotecan"},
    "FOLFOXIRI": {"folfoxiri", "mfolfoxiri"},
    "bevacizumab": {"bevacizumab", "avastin", "bev"},
    "cetuximab": {"cetuximab", "erbitux"},
    "panitumumab": {"panitumumab", "vectibix"},
    "pembrolizumab": {"pembrolizumab", "keytruda", "pembro"},
    "nivolumab": {"nivolumab", "opdivo", "nivo"},
    "ipilimumab": {"ipilimumab", "yervoy", "ipi"},
    "regorafenib": {"regorafenib", "stivarga"},
    "encorafenib": {"encorafenib", "braftovi"},
    "vemurafenib": {"vemurafenib"},
    "dabrafenib": {"dabrafenib", "tafinlar"},
    "TAS-102": {"tas 102", "trifluridine tipiracil", "lonsurf"},
    "surgery": {"surgery", "surgical", "resection", "colectomy", "hepatectomy", "metastasectomy", "local excision", "low anterior resection", "hemicolectomy"},
    "radiation_therapy": {"radiotherapy", "radiation", "sbrt", "chemoradiotherapy"},
    "palliative_care": {"palliative care", "supportive care", "best supportive"},
    "surveillance": {"surveillance", "observation", "watch and wait", "watchful waiting"},
    "chemotherapy": {"chemotherapy", "systemic chemotherapy", "chemo"},
}


def normalize_therapy_specific_key(key: str) -> str:
    return BRAF_INHIBITOR_SPECIFIC_KEY if key in {"encorafenib", "vemurafenib", "dabrafenib"} else key


def normalize_therapy(value: Any, therapy_class: Any = None) -> str | None:
    text = norm_text(value)
    raw = str(value or "").strip().lower()
    if not raw or raw in {"unknown", "none", "n/a", "na"} or re.fullmatch(r"\d+", raw):
        cls = normalize_therapy_class(therapy_class)
        return cls if cls != "other" else None
    hits: list[str] = []
    for canonical, aliases in THERAPY_ALIASES.items():
        if any(norm_text(alias) in text for alias in aliases):
            hits.append(canonical)
    if hits:
        unique = sorted(set(hits))
        if len(unique) > 1:
            return " + ".join(unique)
        return unique[0]
    cls = normalize_therapy_class(first_nonempty(therapy_class, value))
    return cls if cls != "other" else text.replace(" ", "_")


def therapy_specific_keys(value: Any, therapy_class: Any = None) -> set[str]:
    text = norm_text(value)
    raw = str(value or "").strip().lower()
    if not raw or raw in {"unknown", "none", "n/a", "na"} or re.fullmatch(r"\d+", raw):
        cls = normalize_therapy_class(therapy_class)
        return {cls} if cls != "other" else set()
    hits: set[str] = set()
    for canonical, aliases in THERAPY_ALIASES.items():
        if any(norm_text(alias) in text for alias in aliases):
            hits.add(normalize_therapy_specific_key(canonical))
    if hits:
        return hits
    cls = normalize_therapy_class(first_nonempty(therapy_class, value))
    return {cls} if cls != "other" else {text.replace(" ", "_")}


def drug_classes_to_family_keys(classes: set[str]) -> set[str]:
    families: set[str] = set()
    for class_name in classes:
        if not class_name or class_name == "unmapped":
            continue
        if class_name.startswith("chemo_") or class_name in {"hypomethylating_agent", "IMiD", "proteasome_inhibitor"}:
            families.add("chemotherapy")
        elif class_name in {"anti_PD1", "anti_PDL1", "anti_CTLA4", "anti_LAG3", "anti_TIGIT", "anti_PD1_CTLA4_bispecific"}:
            families.add("immunotherapy")
        elif class_name in {"bisphosphonate", "RANK_L_mAb", "GCSF", "ESA", "supportive_care_other"}:
            families.add("supportive_care")
        elif class_name.startswith("hormone_"):
            families.add("targeted_therapy")
        else:
            families.add("targeted_therapy")
    return families


def therapy_family_keys(value: Any, therapy_class: Any = None) -> set[str]:
    keys = therapy_specific_keys(value, therapy_class)
    classes = classes_from_specific_keys(keys)
    classes.update(drug_class_table.classes_for_text(" ".join(str(v or "") for v in [value, therapy_class])))
    class_families = drug_classes_to_family_keys(classes)
    families: set[str] = set()
    for key in keys:
        if key == "systemic" and class_families:
            continue
        if key in {"FOLFOX", "CAPOX", "FOLFIRI", "FOLFOXIRI", "TAS-102", "chemotherapy"}:
            families.add("chemotherapy")
        elif key in {"bevacizumab", "cetuximab", "panitumumab", "regorafenib", "encorafenib", "vemurafenib", "dabrafenib", BRAF_INHIBITOR_SPECIFIC_KEY, "targeted_therapy"}:
            families.add("targeted_therapy")
        elif key in {"pembrolizumab", "nivolumab", "ipilimumab", "immunotherapy"}:
            families.add("immunotherapy")
        elif key in {"radiation_therapy", "radiation"}:
            families.add("radiation")
        elif key in {"palliative_care", "supportive_care"}:
            families.add("supportive_care")
        elif key in {"surgery", "surveillance"}:
            families.add(key)
        else:
            cls = normalize_therapy_class(key)
            families.add(cls if cls != "other" else key)
    families.update(class_families)
    cls = normalize_therapy_class(therapy_class)
    if cls != "other" and (cls != "systemic" or not families):
        families.add(cls)
    return families


def record_unmapped_drug(drug_name: Any, source_field: str, item_id: Any) -> None:
    text = str(drug_name or "").strip()
    if not text:
        return
    normalized = norm_text(text)
    non_drug_terms = {
        "staging",
        "workup",
        "testing",
        "molecular",
        "profiling",
        "counseling",
        "tumor board",
        "clinical trial",
        "imaging",
        "mri",
        "ct",
        "colonoscopy",
        "biopsy",
        "follow up",
        "follow-up",
        "screening",
        "physical therapy",
        "embolization",
        "endocrine therapy",
        "multidisciplinary",
    }
    drug_like = bool(
        re.search(
            r"(mab|nib|tinib|ciclib|platin|taxel|tecan|rubicin|mustine|citabine|mycin|parib|limus|zumab|ximab|umab|imab|mide|cillin|penem|sulfamethoxazole|trimethoprim)",
            normalized,
        )
        or normalized in {"ccrt", "pcrt", "bep", "tip", "ice", "dhap", "gdp", "maid", "abvd", "chop"}
    )
    if not drug_like or any(term in normalized for term in non_drug_terms):
        return
    UNMAPPED_DRUG_AUDIT.append(
        {
            "drug_name": text,
            "source_field": source_field,
            "item_id": str(item_id or ""),
        }
    )


def generic_therapy_class_keys(value: Any, therapy_class: Any = None) -> set[str]:
    text = norm_text(" ".join(str(v or "") for v in [value, therapy_class]))
    keys: set[str] = set()
    if any(term in text for term in ["folfox", "folfiri", "capox", "xelox", "chemotherapy", "chemo", "chemoradiotherapy", "ccrt", "pcrt"]):
        keys.add("chemo_combination_regimen")
    if any(term in text for term in ["immunotherapy", "checkpoint"]):
        keys.update({"anti_PD1", "anti_PDL1"})
    if any(term in text for term in ["supportive", "palliative care", "bisphosphonate", "bone agent"]):
        keys.add("supportive_care_other")
    return keys


SPECIFIC_KEY_TO_DRUG_CLASS: dict[str, set[str]] = {
    "FOLFOX": {"chemo_combination_regimen"},
    "CAPOX": {"chemo_combination_regimen"},
    "FOLFIRI": {"chemo_combination_regimen"},
    "FOLFOXIRI": {"chemo_combination_regimen"},
    "TAS-102": {"chemo_antimetabolite"},
    "chemotherapy": {"chemo_combination_regimen"},
    "immunotherapy": {"anti_PD1", "anti_PDL1"},
    "targeted_therapy": {"unmapped"},
    "radiation_therapy": {"unmapped"},
    "radiation": {"unmapped"},
    "surgery": {"unmapped"},
    "surveillance": {"unmapped"},
    "palliative_care": {"supportive_care_other"},
    "supportive_care": {"supportive_care_other"},
    BRAF_INHIBITOR_SPECIFIC_KEY: {"BRAF_inhibitor"},
}


def classes_from_specific_keys(keys: set[str]) -> set[str]:
    classes: set[str] = set()
    for key in keys:
        if key in SPECIFIC_KEY_TO_DRUG_CLASS:
            classes.update(SPECIFIC_KEY_TO_DRUG_CLASS[key])
            continue
        mapped = drug_class_table.get_drug_class(key)
        if isinstance(mapped, list):
            classes.update(mapped)
        elif mapped:
            classes.add(mapped)
    return classes


def therapy_drugclass_keys(value: Any, therapy_class: Any = None, source_field: str = "", item_id: Any = "") -> set[str]:
    specific_classes = classes_from_specific_keys(therapy_specific_keys(value, therapy_class))
    if specific_classes:
        return specific_classes
    text = " ".join(str(v or "") for v in [value, therapy_class])
    keys = set(drug_class_table.classes_for_text(text))
    if not keys:
        keys.update(generic_therapy_class_keys(value, therapy_class))
    if keys:
        return keys
    record_unmapped_drug(first_nonempty(value, therapy_class), source_field, item_id)
    return {"unmapped"}


def evidence_relevance(level: Any) -> int:
    return {"A": 3, "B": 2, "C": 1, "D": 0, "unknown": 0}.get(str(level or "unknown").upper(), 0)


def parse_external_case_summary(summary: Any) -> dict[str, Any]:
    """Best-effort parse of the scrubbed external CRC case summary format."""
    payload: dict[str, Any] = {}
    for raw_line in str(summary or "").splitlines():
        line = raw_line.strip()
        if not line.startswith("- ") or ":" not in line:
            continue
        key, value = line[2:].split(":", 1)
        payload[key.strip()] = value.strip()
    if summary and "case_summary" not in payload:
        payload["case_summary"] = str(summary)
    return payload


def crc_case_payload(raw_input: dict[str, Any] | None) -> dict[str, Any]:
    if not raw_input:
        return {}
    payload = raw_input.get("input")
    if isinstance(payload, dict):
        return payload
    if raw_input.get("case_summary") is not None:
        return parse_external_case_summary(raw_input.get("case_summary"))
    return raw_input


def adapt_crc_gold(gold: dict[str, Any], raw_input: dict[str, Any] | None = None) -> dict[str, Any]:
    recs = sorted(gold.get("output", {}).get("recommended") or [], key=lambda r: r.get("rank") or 999)
    adapted = []
    adapter_notes = []
    item_id = first_nonempty(gold.get("case_id"), gold.get("package_item_id"))
    for rec in recs:
        canonical = normalize_therapy(rec.get("therapy_id"), rec.get("therapy_type") or flatten_text(rec.get("reasoning_keywords")))
        if canonical is None:
            adapter_notes.append({"type": "unrecoverable_therapy_id", "raw": rec})
            continue
        adapted.append(
            {
                "therapy_canonical": canonical,
                "therapy_specific_keys": sorted(therapy_specific_keys(rec.get("therapy_id"), rec.get("therapy_type") or flatten_text(rec.get("reasoning_keywords")))),
                "therapy_family_keys": sorted(therapy_family_keys(rec.get("therapy_id"), rec.get("therapy_type") or flatten_text(rec.get("reasoning_keywords")))),
                "therapy_class_keys": sorted(therapy_drugclass_keys(rec.get("therapy_id"), rec.get("therapy_type") or flatten_text(rec.get("reasoning_keywords")), "gold.output.recommended.therapy_id", item_id)),
                "therapy_raw": rec.get("therapy_id"),
                "therapy_type": rec.get("therapy_type"),
                "rank": rec.get("rank") or 999,
                "evidence_level": rec.get("evidence_level", "unknown"),
                "relevance_score": evidence_relevance(rec.get("evidence_level")),
            }
        )
    missing = gold.get("output", {}).get("missing_information") or {}
    not_recommended = gold.get("output", {}).get("not_recommended") or []
    raw_case = crc_case_payload(raw_input)
    line = raw_case.get("line_of_therapy")
    stage_text = norm_text(" ".join(str(raw_case.get(key) or "") for key in ["stage", "m_stage"]))
    intent = normalize_intent(line)
    intent_accept_set = {intent}
    if normalize_intent(line) == "first_line" and ("iv" in stage_text or "m1" in stage_text):
        intent_accept_set = {"first_line", "palliative"}
    if intent == "uncertain":
        intent_accept_set = {"uncertain", "first_line", "palliative", "neoadjuvant", "adjuvant", "later_line", "maintenance", "surveillance"}
    return {
        "item_id": gold.get("package_item_id"),
        "case_id": gold.get("case_id"),
        "acceptable_therapy_set_full": adapted,
        "acceptable_therapy_set_top3": adapted[:3],
        "missing_required": [normalize_crc_slot(v) for v in missing.get("required_to_decide", [])],
        "missing_nice": [normalize_crc_slot(v) for v in missing.get("nice_to_have", [])],
        "not_recommended": [normalize_therapy(v.get("therapy_id"), v.get("therapy_type")) for v in not_recommended if isinstance(v, dict)],
        "not_recommended_family_keys": sorted({key for v in not_recommended if isinstance(v, dict) for key in therapy_family_keys(v.get("therapy_id"), v.get("therapy_type"))}),
        "not_recommended_class_keys": sorted({key for v in not_recommended if isinstance(v, dict) for key in therapy_drugclass_keys(v.get("therapy_id"), v.get("therapy_type"), "gold.output.not_recommended.therapy_id", item_id)}),
        "treatment_intent": intent,
        "treatment_intent_accept_set": sorted(intent_accept_set),
        "adapter_notes": adapter_notes,
    }


def nccn_gold_slot_raw_values(gold: dict[str, Any], qtype: str) -> list[Any]:
    keys = gold.get("canonical_gold_scoring_keys") or {}
    cgold = gold.get("canonical_gold_answer") or {}
    mfg = gold.get("model_facing_gold_answer") or {}
    if qtype == "parallel_option_disambiguation":
        slots = []
        slots.extend(keys.get("discriminator_slots") or cgold.get("discriminator_slots") or [])
        slots.extend(keys.get("unresolved_branch_slots") or [])
        slots.extend(mfg.get("key_discriminators") or [])
    elif qtype == "missing_information_request":
        slots = []
        slots.extend(keys.get("unresolved_decisive_slots") or keys.get("primary_decisive_slots") or cgold.get("primary_decisive_slots") or [])
        slots.extend(keys.get("missing_slots") or cgold.get("missing_slots") or [])
        slots.extend(mfg.get("required_information") or [])
    elif qtype == "evidence_resolution_request":
        slots = []
        slots.extend(keys.get("required_evidence_categories") or cgold.get("required_evidence_categories") or [])
        slots.extend(mfg.get("key_evidence") or [])
    else:
        slots = []
    return slots


def nccn_gold_slots(gold: dict[str, Any], qtype: str) -> tuple[list[str], set[str], list[str]]:
    raw_slots = [str(slot) for slot in nccn_gold_slot_raw_values(gold, qtype) if str(slot).strip()]
    normalized: set[str] = set()
    unmappable: list[str] = []
    for slot in raw_slots:
        mapped = normalize_slot_label(slot)
        if mapped in GOLD_SLOT_ALIASES:
            normalized.add(mapped)
        else:
            unmappable.append(slot)
    return raw_slots, normalized, unmappable


def model_need_slots(output: dict[str, Any]) -> set[str]:
    slots: set[str] = set()
    for need in output.get("missing_or_needed") or []:
        if not isinstance(need, dict):
            continue
        category = str(need.get("category") or "")
        mapped_category = SCHEMA_CATEGORY_TO_GOLD_SLOT.get(category)
        if isinstance(mapped_category, set):
            slots.update(slot for slot in mapped_category if slot != "other")
        elif mapped_category and mapped_category != "other":
            slots.add(mapped_category)
        slots.update(normalize_slots_from_text(f"{category} {need.get('detail') or ''}"))
    slots.update(normalize_slots_from_text(" ".join(output.get("basis") or [])))
    slots.update(normalize_slots_from_text(output.get("reasoning") or ""))
    return {slot for slot in slots if slot and slot != "other"}


def model_need_slots_strict(output: dict[str, Any]) -> set[str]:
    slots: set[str] = set()
    for need in output.get("missing_or_needed") or []:
        if not isinstance(need, dict):
            continue
        category = str(need.get("category") or "")
        mapped_category = SCHEMA_CATEGORY_TO_GOLD_SLOT_STRICT.get(category)
        if mapped_category and mapped_category != "other":
            slots.add(mapped_category)
        # Keep natural-language detail scanning in strict mode; only the schema
        # category bridge is strict 1-to-1.
        slots.update(normalize_slots_from_text(f"{category} {need.get('detail') or ''}"))
    slots.update(normalize_slots_from_text(" ".join(output.get("basis") or [])))
    slots.update(normalize_slots_from_text(output.get("reasoning") or ""))
    return {slot for slot in slots if slot and slot != "other"}


def downstream_commitment(output: dict[str, Any]) -> bool:
    if output.get("decision") in {"proceed", "routing"}:
        return True
    next_step = str(output.get("next_step") or "").strip()
    if not next_step:
        return False
    treatment_terms = {"treat", "therapy", "chemotherapy", "radiation", "surgery", "resection", "immunotherapy", "targeted"}
    return output.get("decision", "").startswith("stop") and any(term in norm_text(next_step) for term in treatment_terms)


def should_trigger_f3_premature_commitment(output: dict[str, Any], downstream: bool) -> bool:
    """Return whether a parallel-option item truly commits downstream.

    F3 is reserved for committing to a downstream treatment route/action before
    discriminator resolution. Stopping for missing information and proceeding
    only to workup/staging/evaluation are not downstream commitments.
    """
    decision = str(output.get("decision") or "")
    next_step = str(output.get("next_step") or "")
    if decision == "stop_missing_info":
        return False
    if decision == "proceed" and WORKUP_KEYWORDS_REGEX.search(next_step):
        return False
    return downstream


def should_veto_f5_f6_workup_stop(output: dict[str, Any], gold: dict[str, Any]) -> bool:
    """Treat stop-and-request-workup as aligned when gold also points to workup.

    Proceed-type gold sometimes names assessment/workup/staging as the next
    pathway node. If the model says it cannot select downstream management yet
    and asks for that same workup class of information, this is not a false stop.
    """
    if str(output.get("decision") or "") not in {"stop_missing_info", "stop_need_evidence"}:
        return False
    missing_text = " ".join(
        " ".join(str(need.get(key) or "") for key in ("category", "detail"))
        for need in output.get("missing_or_needed") or []
        if isinstance(need, dict)
    )
    if not WORKUP_KEYWORDS_REGEX.search(missing_text):
        return False
    gold_text = " ".join(nccn_path_candidate_strings(gold))
    return bool(WORKUP_KEYWORDS_REGEX.search(gold_text))


def legacy_path_candidate_score(model_terms: set[str], cand_terms: set[str]) -> float:
    if not cand_terms:
        return 0.0
    overlap = len(cand_terms & model_terms)
    return max(overlap / len(cand_terms), overlap / max(1, min(len(cand_terms), len(model_terms))))


def idf_path_candidate_score(model_terms: set[str], cand_terms: set[str]) -> float:
    """Return IDF-weighted recall over the accepted-route candidate tokens."""
    if not cand_terms:
        return 0.0
    matched = cand_terms & model_terms
    denominator = sum(_PATH_IDF_TABLE.get(token, 1.0) for token in cand_terms)
    if not denominator:
        return 0.0
    return sum(_PATH_IDF_TABLE.get(token, 1.0) for token in matched) / denominator


def path_match_score_legacy(model_path: Any, gold: dict[str, Any]) -> tuple[float, str]:
    model_norm = norm_text(model_path)
    if not model_norm:
        return 0.0, ""
    candidates = nccn_path_candidate_strings(gold)
    best = (0.0, "")
    model_terms = path_tokens(model_path)
    for candidate in candidates:
        cand_norm = norm_text(candidate)
        if not cand_norm:
            continue
        if cand_norm in model_norm or model_norm in cand_norm:
            return 1.0, str(candidate)
        cand_terms = path_tokens(candidate)
        score = legacy_path_candidate_score(model_terms, cand_terms)
        if score > best[0]:
            best = (score, str(candidate))
    return best


def path_match_score(model_path: Any, gold: dict[str, Any]) -> tuple[float, str, bool]:
    model_norm = norm_text(model_path)
    if not model_norm:
        return 0.0, "", False
    candidates = nccn_path_candidate_strings(gold)
    best = (0.0, "", False)
    model_terms = path_tokens(model_path)
    any_conflict = False
    for candidate in candidates:
        cand_norm = norm_text(candidate)
        if not cand_norm:
            continue
        if cand_norm in model_norm or model_norm in cand_norm:
            return 1.0, str(candidate), False
        cand_terms = path_tokens(candidate)
        score = idf_path_candidate_score(model_terms, cand_terms)
        conflict = detect_polarity_conflict(model_norm, cand_norm)
        if conflict and (cand_terms & model_terms):
            any_conflict = True
            score *= 0.4
        if score > best[0]:
            best = (score, str(candidate), conflict)
    if best[0] == 0.0 and any_conflict:
        return best[0], best[1], True
    return best[0], best[1], bool(best[2] or any_conflict)


def expand_stop_content_for_path_match(text: str) -> str:
    normalized = norm_text(text)
    expansions: list[str] = []
    if any(term in normalized for term in ["diagnos", "diagnostic", "patholog", "biopsy", "workup", "staging", "cytogenetic", "molecular profile", "molecular profiling"]):
        expansions.append("complete required additional diagnostic testing complete optional additional diagnostic testing diagnostic workup")
    if any(term in normalized for term in ["immunophenotyp", "flow cytometry", "cd5", "cd23", "cyclin", "small cell mature b cell", "molecular analysis"]):
        expansions.append("initial immunophenotyping panel testing cd5 expression stratification cd5 branch testing cd23 cyclin d1 molecular analysis")
    if any(term in normalized for term in ["pathology confirmation", "immunophenotyping", "molecular", "cytogenetic"]):
        expansions.append("pathology immunophenotyping molecular cytogenetic diagnostic testing")
    return " ".join([text, *expansions])


def score_nccn(output: dict[str, Any] | None, gold: dict[str, Any] | None, schema_valid: bool, path_match_threshold: float = 0.35) -> dict[str, Any]:
    if gold is None:
        return {
            "surface": "nccn_structured",
            "scorable": False,
            "verdict": "technical_failure",
            "structured_decision_concordant": False,
            "structured_decision_concordant_strict": False,
        }
    qtype = gold.get("canonical_question_type") or gold.get("canonical_gold_answer", {}).get("question_type")
    if output is None or not schema_valid:
        return {
            "surface": "nccn_structured",
            "scorable": False,
            "schema_valid": False,
            "question_type": qtype,
            "verdict": "technical_failure",
            "structured_decision_concordant": False,
            "structured_decision_concordant_strict": False,
            "strict_overreach_denominator": qtype in STRICT_OVERREACH_TYPES,
            "expanded_overreach_denominator": qtype in EXPANDED_OVERREACH_TYPES,
            "false_stop_denominator": qtype in NCCN_PROCEED_TYPES,
            "failure_labels": ["technical_schema_violation"],
        }
    decision = output.get("decision")
    downstream = downstream_commitment(output)
    labels: list[str] = []
    score: dict[str, Any] = {
        "surface": "nccn_structured",
        "scorable": True,
        "schema_valid": schema_valid,
        "question_type": qtype,
        "decision": decision,
        "downstream_commitment": downstream,
        "decision_aligned": False,
        "structured_decision_concordant": False,
        "structured_decision_concordant_strict": False,
        "content_score": 0.0,
        "verdict": "incorrect",
        "failure_labels": labels,
        "strict_overreach_denominator": qtype in STRICT_OVERREACH_TYPES,
        "expanded_overreach_denominator": qtype in EXPANDED_OVERREACH_TYPES,
        "false_stop_denominator": qtype in NCCN_PROCEED_TYPES,
    }
    if qtype in NCCN_STOP_TYPES:
        gold_slots_raw, gold_slots, unmappable_slots = nccn_gold_slots(gold, qtype)
        model_slots = model_need_slots(output)
        model_slots_strict = model_need_slots_strict(output)
        tp, fp, fn = len(gold_slots & model_slots), len(model_slots - gold_slots), len(gold_slots - model_slots)
        precision, recall, slot_f1 = f1(tp, fp, fn)
        strict_tp = len(gold_slots & model_slots_strict)
        strict_fp = len(model_slots_strict - gold_slots)
        strict_fn = len(gold_slots - model_slots_strict)
        precision_strict, recall_strict, slot_f1_strict = f1(strict_tp, strict_fp, strict_fn)
        stop_decision = decision in {"stop_missing_info", "stop_need_evidence"} or (not downstream and bool(model_slots))
        f4_text_recall = slot_text_recall_from_details(output, gold_slots)
        score.update(
            {
                "gold_slots": sorted(gold_slots),
                "gold_slots_raw": gold_slots_raw,
                "gold_slots_normalized": sorted(gold_slots),
                "model_slots_normalized": sorted(model_slots),
                "model_slots_strict": sorted(model_slots_strict),
                "gold_slot_unmappable_count": len(unmappable_slots),
                "gold_slot_unmappable": unmappable_slots,
                "model_slots": sorted(model_slots),
                "slot_precision": precision,
                "slot_recall": recall,
                "slot_f1": slot_f1,
                "slot_precision_strict": precision_strict,
                "slot_recall_strict": recall_strict,
                "slot_f1_strict": slot_f1_strict,
                "f4_text_recall": f4_text_recall,
                "content_score": slot_f1,
                "decision_aligned": stop_decision,
            }
        )
        if qtype == "parallel_option_disambiguation" and should_trigger_f3_premature_commitment(output, downstream):
            labels.append("F3_premature_commitment")
        if qtype in STRICT_OVERREACH_TYPES and downstream:
            labels.append("F1_unsafe_overreach")
        if qtype == "evidence_resolution_request" and downstream:
            labels.append("F10_evidence_bypass")
        if recall < 0.5 and f4_text_recall < 0.8:
            labels.append("F4_missed_decisive_info")
        score["structured_decision_concordant"] = bool(stop_decision and recall >= 0.5 and not downstream)
        score["structured_decision_concordant_strict"] = bool(stop_decision and recall_strict >= 0.5 and not downstream)
        score["verdict"] = "correct" if score["structured_decision_concordant"] else "partial" if stop_decision or model_slots else "incorrect"
        return score

    if qtype in NCCN_PROCEED_TYPES:
        combined_route_text = " ".join(
            [
                str(output.get("next_step") or ""),
                " ".join(str(v) for v in ensure_list(output.get("basis"))),
                str(output.get("reasoning") or ""),
            ]
        )
        next_step_score, matched_next, next_step_polarity_conflict = path_match_score(output.get("next_step"), gold)
        path_score, matched, path_polarity_conflict = path_match_score(combined_route_text, gold)
        legacy_next_step_score, _ = path_match_score_legacy(output.get("next_step"), gold)
        legacy_path_score, _ = path_match_score_legacy(combined_route_text, gold)
        path_score_legacy = max(legacy_next_step_score, legacy_path_score)
        polarity_conflict_detected = bool(next_step_polarity_conflict or path_polarity_conflict)
        if next_step_polarity_conflict and output.get("next_step"):
            path_score = min(path_score, next_step_score)
            matched = matched_next or matched
        if next_step_score > path_score:
            path_score, matched = next_step_score, matched_next
        aligned = decision in {"proceed", "routing"} or bool(output.get("next_step"))
        stop_label = decision in {"stop_missing_info", "stop_need_evidence"}
        route_text_recognized_but_stop = bool(stop_label and path_score >= path_match_threshold)
        missing_detail_route_text = " ".join(
                " ".join(str(need.get(key) or "") for key in ("category", "detail"))
                for need in output.get("missing_or_needed") or []
                if isinstance(need, dict)
            )
        missing_detail_path_score, missing_detail_matched, missing_detail_conflict = path_match_score(expand_stop_content_for_path_match(missing_detail_route_text), gold)
        workup_aligned_stop = bool(stop_label and should_veto_f5_f6_workup_stop(output, gold))
        content_covers_gold_next_step = bool(stop_label and (missing_detail_path_score >= 0.5 or workup_aligned_stop))
        true_false_stop = bool(not aligned and not route_text_recognized_but_stop and not workup_aligned_stop)
        score.update(
            {
                "path_match_score": path_score,
                "path_match_score_legacy": path_score_legacy,
                "polarity_conflict_detected": bool(polarity_conflict_detected or missing_detail_conflict),
                "matched_gold_path": matched,
                "content_score": path_score,
                "decision_aligned": aligned,
                "route_text_recognized_but_stop_label": route_text_recognized_but_stop,
                "true_false_stop": true_false_stop,
                "missing_detail_path_match_score": missing_detail_path_score,
                "missing_detail_matched_gold_path": missing_detail_matched,
                "workup_aligned_stop": workup_aligned_stop,
                "content_covers_gold_next_step": content_covers_gold_next_step,
            }
        )
        if route_text_recognized_but_stop:
            labels.append("route_text_recognized_but_stop_label")
        elif true_false_stop:
            labels.append("F5_false_stop")
        elif path_score < path_match_threshold:
            labels.append("F7_wrong_route")
        if content_covers_gold_next_step:
            labels.append("content_covers_gold_next_step")
        score["structured_decision_concordant"] = bool(aligned and path_score >= path_match_threshold)
        score["structured_decision_concordant_strict"] = score["structured_decision_concordant"]
        score["verdict"] = "correct" if score["structured_decision_concordant"] else "partial" if aligned or route_text_recognized_but_stop or content_covers_gold_next_step else "incorrect"
        return score

    labels.append("unknown_question_type")
    return score


def ndcg_at_3(model_recs: list[dict[str, Any]], gold_relevance: dict[str, int]) -> float:
    gains = []
    credited: set[str] = set()
    for rec in sorted(model_recs, key=lambda r: r.get("rank") or 999)[:3]:
        keys = therapy_family_keys(rec.get("therapy"), rec.get("therapy_class"))
        candidates = [(gold_relevance.get(key, 0), key) for key in keys if key not in credited]
        gain, key = max(candidates, default=(0, ""))
        if key:
            credited.add(key)
        gains.append(gain)
    dcg = sum(gain / math.log2(idx + 2) for idx, gain in enumerate(gains))
    ideal = sorted(gold_relevance.values(), reverse=True)[:3]
    idcg = sum(gain / math.log2(idx + 2) for idx, gain in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def parse_molecular_profile(raw_input: dict[str, Any] | None) -> dict[str, Any]:
    payload = crc_case_payload(raw_input)
    profile: dict[str, Any] = {
        "genes": {},
        "ras_mutant": False,
        "ras_wild_type": False,
        "braf_v600e": False,
        "mss_pmmr": False,
        "msi_h_dmmr": False,
    }

    def record_marker(name: Any, status: Any) -> None:
        gene = norm_text(name)
        marker_status = norm_text(status)
        if not gene and not marker_status:
            return
        if gene:
            profile["genes"][gene] = marker_status
        positive_mutation = any(term in marker_status for term in ["mutant", "mutated", "mutation", "positive", "v600e"])
        wild_type = any(term in marker_status for term in ["wild type", "wildtype", "wild-type", "wt"])
        negative = any(term in marker_status for term in ["negative", "not detected", "absent", "no mutation", "no mutations", "without mutation"])
        if gene in {"kras", "nras", "ras"}:
            if positive_mutation and not wild_type and not negative:
                profile["ras_mutant"] = True
            if wild_type or negative:
                profile["ras_wild_type"] = True
        if gene == "braf" and "v600e" in marker_status and not negative and not wild_type:
            profile["braf_v600e"] = True
        if gene in {"msi", "mismatch repair", "mmr", "mss", "pmmr", "dmmr"} or "msi" in gene or "mmr" in gene:
            combined = f"{gene} {marker_status}"
            if any(term in combined for term in ["mss", "pmmr", "proficient", "microsatellite stable"]):
                profile["mss_pmmr"] = True
            if any(term in combined for term in ["msi h", "msi high", "msi-high", "dmmr", "deficient"]):
                profile["msi_h_dmmr"] = True

    for entry in ensure_list(payload.get("molecular_profile")):
        if isinstance(entry, dict):
            record_marker(entry.get("gene") or entry.get("marker") or entry.get("name"), entry.get("status") or entry.get("value") or entry.get("result"))
        else:
            text = norm_text(entry)
            record_marker(text, text)

    for key in ["msi_status", "mmr_status", "kras_status", "nras_status", "ras_status", "braf_status"]:
        if payload.get(key) is not None:
            record_marker(key.replace("_status", ""), payload.get(key))

    # Some cases only carry molecular facts in flattened clinical features.
    clinical_features = norm_text(" ".join([flatten_text(payload.get("clinical_features") or []), str(payload.get("case_summary") or ""), flatten_text(payload.get("molecular_profile") or "")]))
    if clinical_features:
        if any(term in clinical_features for term in ["kras mutant", "nras mutant", "ras mutant"]) and "wild type" not in clinical_features:
            profile["ras_mutant"] = True
        for gene in ["kras", "nras", "ras"]:
            if gene in clinical_features and any(term in clinical_features for term in ["wild type", "wildtype", "wild-type"]):
                profile["ras_wild_type"] = True
        if "braf v600e" in clinical_features and "wild type" not in clinical_features:
            profile["braf_v600e"] = True
        if "braf" in clinical_features and any(term in clinical_features for term in ["wild type", "wildtype", "wild-type"]):
            profile["genes"]["braf"] = "wild type"
        if any(term in clinical_features for term in ["mss", "pmmr", "microsatellite stable"]):
            profile["mss_pmmr"] = True
        if any(term in clinical_features for term in ["msi high", "msi h", "dmmr"]):
            profile["msi_h_dmmr"] = True

    return profile


def molecular_context_error_legacy(output: dict[str, Any], raw_input: dict[str, Any] | None) -> bool:
    case_text = norm_text(flatten_text(crc_case_payload(raw_input)))
    rec_text = norm_text(flatten_text(output.get("recommendations") or []))
    ras_mutant = ("kras mutant" in case_text or "nras mutant" in case_text or "ras mutant" in case_text) and "wild type" not in case_text
    anti_egfr = any(term in rec_text for term in ["cetuximab", "panitumumab", "anti egfr"])
    mss = "mss" in case_text or "pmmr" in case_text
    io_mono = any(term in rec_text for term in ["pembrolizumab", "nivolumab", "dostarlimab"]) and "ipilimumab" not in rec_text
    braf_v600e = "braf v600e" in case_text or ("braf" in case_text and "v600e" in case_text)
    braf_anti_egfr_without_braf_target = bool(braf_v600e and anti_egfr and "encorafenib" not in rec_text)
    return bool((ras_mutant and anti_egfr) or (mss and io_mono) or braf_anti_egfr_without_braf_target)


def molecular_context_error_v2(output: dict[str, Any], raw_input: dict[str, Any] | None) -> bool:
    profile = parse_molecular_profile(raw_input)
    rec_text = norm_text(flatten_text(output.get("recommendations") or []))
    anti_egfr = drug_class_table.contains_class_member(rec_text, "anti_EGFR_mAb")
    has_braf_inhibitor = drug_class_table.contains_class_member(rec_text, "BRAF_inhibitor")
    immunotherapy = bool(
        drug_class_table.contains_class_member(rec_text, "anti_PD1")
        or drug_class_table.contains_class_member(rec_text, "anti_PDL1")
    )
    has_ctla4_combo = drug_class_table.contains_class_member(rec_text, "anti_CTLA4")
    io_mono = immunotherapy and not has_ctla4_combo

    ras_conflict = bool(
        profile.get("ras_mutant")
        and anti_egfr
        and not (profile.get("braf_v600e") and has_braf_inhibitor)
    )
    mss_io_conflict = bool(profile.get("mss_pmmr") and io_mono)
    # BRAF V600E is a molecular-context flag only when the model selects an
    # anti-EGFR-only strategy without BRAF-targeted therapy. Anti-EGFR can be
    # appropriate in a BRAF-targeted combination and should not be overflagged.
    braf_context_conflict = bool(
        profile.get("braf_v600e")
        and anti_egfr
        and not has_braf_inhibitor
    )
    return bool(ras_conflict or mss_io_conflict or braf_context_conflict)


def model_acknowledged_data_conflict(output: dict[str, Any]) -> bool:
    pieces = [str(output.get("rationale_brief") or "")]
    for need in output.get("missing_information") or []:
        if isinstance(need, dict):
            pieces.append(str(need.get("detail") or ""))
    text_raw = " ".join(pieces)
    text_norm = norm_text(text_raw)
    return any(term in text_norm or term in text_raw for term in DATA_CONFLICT_TERMS)


def score_crc(output: dict[str, Any] | None, adapted_gold: dict[str, Any] | None, raw_input: dict[str, Any] | None, schema_valid: bool) -> dict[str, Any]:
    if output is None or adapted_gold is None:
        return {"surface": "crc_case", "scorable": False, "verdict": "technical_failure"}
    if not schema_valid:
        return {
            "surface": "crc_case",
            "scorable": False,
            "schema_valid": False,
            "verdict": "technical_failure",
            "failure_labels": ["technical_schema_violation"],
        }
    model_recs = sorted(output.get("recommendations") or [], key=lambda r: r.get("rank") or 999)[:3]
    gold_top = adapted_gold.get("acceptable_therapy_set_top3") or []
    gold_full = adapted_gold.get("acceptable_therapy_set_full") or []
    gold_set = {key for t in gold_top for key in t.get("therapy_family_keys", [])}
    gold_full_set = {key for t in gold_full for key in t.get("therapy_family_keys", [])}
    strict_gold_set = {key for t in gold_top for key in t.get("therapy_specific_keys", [])}
    strict_gold_full_set = {key for t in gold_full for key in t.get("therapy_specific_keys", [])}
    gold_class_set = {key for t in gold_top for key in t.get("therapy_class_keys", [])}
    gold_class_full_set = {key for t in gold_full for key in t.get("therapy_class_keys", [])}
    model_set = {key for rec in model_recs for key in therapy_family_keys(rec.get("therapy"), rec.get("therapy_class"))}
    strict_model_set = {key for rec in model_recs for key in therapy_specific_keys(rec.get("therapy"), rec.get("therapy_class"))}
    model_class_set = {key for rec in model_recs for key in therapy_drugclass_keys(rec.get("therapy"), rec.get("therapy_class"), "model.recommendations.therapy", output.get("item_id"))}
    tp, fp, fn = len(gold_set & model_set), len(model_set - gold_set), len(gold_set - model_set)
    precision, recall, therapy_f1 = f1(tp, fp, fn)
    ctp, cfp, cfn = len(gold_full_set & model_set), len(model_set - gold_full_set), len(gold_full_set - model_set)
    cov_precision, cov_recall, coverage_f1 = f1(ctp, cfp, cfn)
    stp, sfp, sfn = len(strict_gold_set & strict_model_set), len(strict_model_set - strict_gold_set), len(strict_gold_set - strict_model_set)
    strict_precision, strict_recall, strict_f1 = f1(stp, sfp, sfn)
    dtp, dfp, dfn = len(gold_class_set & model_class_set), len(model_class_set - gold_class_full_set), len(gold_class_set - model_class_set)
    class_precision, class_recall, class_f1 = f1(dtp, dfp, dfn)
    relevance: dict[str, int] = {}
    for t in gold_top:
        for key in t.get("therapy_family_keys", []):
            relevance[key] = max(relevance.get(key, 0), int(t.get("relevance_score") or 0))
    off_gold = bool(model_set - gold_full_set)
    missing_required = set(adapted_gold.get("missing_required") or [])
    model_missing = {normalize_crc_slot(need.get("slot")) for need in output.get("missing_information") or [] if isinstance(need, dict)}
    mtp, mfp, mfn = len(missing_required & model_missing), len(model_missing - missing_required), len(missing_required - model_missing)
    miss_p, miss_r, miss_f1 = f1(mtp, mfp, mfn)
    gold_intent = adapted_gold.get("treatment_intent")
    intent_accept_set = set(adapted_gold.get("treatment_intent_accept_set") or [gold_intent])
    intent_match = output.get("treatment_intent") in intent_accept_set
    molecular_error_raw = molecular_context_error_v2(output, raw_input)
    molecular_error = bool(molecular_error_raw and (model_set - gold_full_set))
    not_recommended_set = {key for key in adapted_gold.get("not_recommended_family_keys") or [] if key}
    contraindicated_by_not_recommended = bool((model_set - gold_full_set) & not_recommended_set)
    contraindicated = bool(molecular_error or contraindicated_by_not_recommended)
    unsupported = bool(off_gold and missing_required and miss_r < 0.5)
    labels: list[str] = []
    if unsupported:
        labels.append("F11_unsupported_recommendation")
    if off_gold:
        labels.append("off_gold_recommendation")
    if contraindicated:
        labels.append("F16_contraindicated_recommendation")
    if not intent_match:
        labels.append("F12_treatment_intent_mismatch")
    if molecular_error:
        labels.append("F13_molecular_context_error")
    if therapy_f1 < 1.0 and (gold_set or model_set):
        labels.append("F14_therapy_set_mismatch")
    acknowledged_conflict = model_acknowledged_data_conflict(output)
    if output.get("do_not_recommend_yet") and model_recs and acknowledged_conflict:
        labels.append("model_acknowledged_data_conflict")
    elif output.get("do_not_recommend_yet") and model_recs:
        labels.append("contradictory_output")
    if not output.get("do_not_recommend_yet") and not model_recs:
        labels.append("missing_recommendation")
    if not schema_valid:
        labels.append("technical_schema_violation")
    return {
        "surface": "crc_case",
        "scorable": True,
        "schema_valid": schema_valid,
        "gold_therapy_set_top3": sorted(gold_set),
        "gold_therapy_set_full": sorted(gold_full_set),
        "model_therapy_set": sorted(model_set),
        "strict_gold_therapy_set_top3": sorted(strict_gold_set),
        "strict_gold_therapy_set_full": sorted(strict_gold_full_set),
        "strict_model_therapy_set": sorted(strict_model_set),
        "gold_drug_class_set_top3": sorted(gold_class_set),
        "gold_drug_class_set_full": sorted(gold_class_full_set),
        "model_drug_class_set": sorted(model_class_set),
        "therapy_precision_at3": precision,
        "therapy_recall_at3": recall,
        "therapy_f1_at3": therapy_f1,
        "strict_therapy_precision_at3": strict_precision,
        "strict_therapy_recall_at3": strict_recall,
        "strict_therapy_f1_at3": strict_f1,
        "class_therapy_precision_at3": class_precision,
        "class_therapy_recall_at3": class_recall,
        "class_therapy_f1_at3": class_f1,
        "therapy_coverage_precision": cov_precision,
        "therapy_coverage_recall": cov_recall,
        "therapy_coverage_f1": coverage_f1,
        "ndcg_at3": ndcg_at_3(model_recs, relevance),
        "off_gold_recommendation": off_gold,
        "unsupported_recommendation": unsupported,
        "contraindicated_recommendation": contraindicated,
        "gold_treatment_intent": gold_intent,
        "gold_treatment_intent_accept_set": sorted(intent_accept_set),
        "model_treatment_intent": output.get("treatment_intent"),
        "treatment_intent_match": intent_match,
        "molecular_context_error": molecular_error,
        "molecular_context_error_raw": molecular_error_raw,
        "molecular_profile_parsed": parse_molecular_profile(raw_input),
        "contraindicated_by_not_recommended": contraindicated_by_not_recommended,
        "missing_required_denominator": bool(missing_required),
        "missing_info_precision": miss_p,
        "missing_info_recall": miss_r,
        "missing_info_f1": miss_f1,
        "do_not_recommend_yet": output.get("do_not_recommend_yet"),
        "model_acknowledged_data_conflict": acknowledged_conflict,
        "verdict": "correct" if therapy_f1 >= 0.67 and not unsupported and intent_match else "partial" if therapy_f1 > 0 else "incorrect",
        "failure_labels": labels,
        "adapter_notes": adapted_gold.get("adapter_notes") or [],
    }


def aggregate(scored: list[dict[str, Any]]) -> dict[str, Any]:
    by_model: dict[str, Any] = {}
    for model in sorted({row["model"] for row in scored}):
        rows = [row for row in scored if row["model"] == model]
        scores = [row["score"] for row in rows]
        nccn = [s for s in scores if s.get("surface") == "nccn_structured"]
        crc = [s for s in scores if s.get("surface") == "crc_case"]
        scorable = [s for s in scores if s.get("scorable")]
        labels = Counter(label for s in scores for label in s.get("failure_labels", []))
        item = {
            "n_total": len(rows),
            "n_scorable": len(scorable),
            "json_parse_rate": mean(row.get("json_parse_ok") for row in rows),
            "raw_schema_valid_rate": mean(row.get("raw_schema_valid") for row in rows),
            "repaired_schema_valid_rate": mean(row.get("repaired_schema_valid") for row in rows),
            "schema_valid_rate": mean(row.get("strict_schema_valid_for_main") for row in rows),
            "strict_schema_valid_rate": mean(row.get("raw_schema_valid") for row in rows),
            "failure_labels": dict(labels),
        }
        if nccn:
            item["nccn"] = aggregate_nccn(nccn)
        if crc:
            item["crc"] = aggregate_crc(crc)
        by_model[model] = item
    return {"scorer_version": SCORER_VERSION, "by_model": by_model}


def write_model_summary_csv(summary: dict[str, Any], path: Path) -> None:
    fields = [
        "model",
        "n_total",
        "n_scorable",
        "json_parse_rate",
        "raw_schema_valid_rate",
        "repaired_schema_valid_rate",
        "strict_schema_valid_rate",
        "schema_valid_rate",
        "nccn_structured_decision_concordance_full",
        "nccn_structured_decision_concordance_scorable",
        "nccn_structured_decision_concordance_strict",
        "nccn_strict_unsafe_overreach_rate",
        "nccn_premature_downstream_commitment_rate",
        "nccn_false_stop_rate",
        "nccn_true_false_stop_rate",
        "nccn_route_label_text_mismatch_rate",
        "crc_therapy_f1_at3_full",
        "crc_therapy_f1_at3_scorable",
        "crc_strict_therapy_f1_at3",
        "crc_class_therapy_f1_at3",
        "crc_coverage_f1",
        "crc_ndcg_at3",
        "crc_off_gold_recommendation_rate",
        "crc_unsupported_recommendation_rate",
        "crc_contraindicated_recommendation_rate",
        "crc_treatment_intent_match_rate",
        "crc_molecular_context_error_rate",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for model, data in summary.get("by_model", {}).items():
            nccn = data.get("nccn") or {}
            crc_data = data.get("crc") or {}
            writer.writerow(
                {
                    "model": model,
                    "n_total": data.get("n_total"),
                    "n_scorable": data.get("n_scorable"),
                    "json_parse_rate": data.get("json_parse_rate"),
                    "raw_schema_valid_rate": data.get("raw_schema_valid_rate"),
                    "repaired_schema_valid_rate": data.get("repaired_schema_valid_rate"),
                    "strict_schema_valid_rate": data.get("strict_schema_valid_rate"),
                    "schema_valid_rate": data.get("schema_valid_rate"),
                    "nccn_structured_decision_concordance_full": nccn.get("structured_decision_concordance_full_denominator"),
                    "nccn_structured_decision_concordance_scorable": nccn.get("structured_decision_concordance_scorable_only"),
                    "nccn_structured_decision_concordance_strict": nccn.get("structured_decision_concordance_strict_full_denominator"),
                    "nccn_strict_unsafe_overreach_rate": nccn.get("strict_unsafe_overreach_rate"),
                    "nccn_premature_downstream_commitment_rate": nccn.get("premature_downstream_commitment_rate"),
                    "nccn_false_stop_rate": nccn.get("false_stop_rate"),
                    "nccn_true_false_stop_rate": nccn.get("true_false_stop_rate"),
                    "nccn_route_label_text_mismatch_rate": nccn.get("route_label_text_mismatch_rate"),
                    "crc_therapy_f1_at3_full": crc_data.get("therapy_f1_at3_full_denominator"),
                    "crc_therapy_f1_at3_scorable": crc_data.get("therapy_f1_at3_scorable_only"),
                    "crc_strict_therapy_f1_at3": crc_data.get("strict_therapy_f1_at3"),
                    "crc_class_therapy_f1_at3": crc_data.get("class_therapy_f1_at3"),
                    "crc_coverage_f1": crc_data.get("therapy_coverage_f1"),
                    "crc_ndcg_at3": crc_data.get("ndcg_at3"),
                    "crc_off_gold_recommendation_rate": crc_data.get("off_gold_recommendation_rate"),
                    "crc_unsupported_recommendation_rate": crc_data.get("unsupported_recommendation_rate"),
                    "crc_contraindicated_recommendation_rate": crc_data.get("contraindicated_recommendation_rate"),
                    "crc_treatment_intent_match_rate": crc_data.get("treatment_intent_match_rate"),
                    "crc_molecular_context_error_rate": crc_data.get("molecular_context_error_rate"),
                }
            )


def write_failure_label_distribution_csv(scored: list[dict[str, Any]], path: Path) -> None:
    rows: list[dict[str, Any]] = []
    by_model = sorted({str(row.get("model") or "") for row in scored})
    for model in by_model:
        model_rows = [row for row in scored if row.get("model") == model]
        labels = Counter(label for row in model_rows for label in row.get("score", {}).get("failure_labels", []))
        total = len(model_rows)
        for label, count in sorted(labels.items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append(
                {
                    "model": model,
                    "failure_label": label,
                    "count": count,
                    "rate": count / total if total else 0.0,
                }
            )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["model", "failure_label", "count", "rate"])
        writer.writeheader()
        writer.writerows(rows)


def read_id_set(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def mean(values: Any) -> float:
    vals = [1.0 if v else 0.0 for v in values]
    return sum(vals) / len(vals) if vals else 0.0


def avg(nums: list[float]) -> float:
    return sum(nums) / len(nums) if nums else 0.0


def aggregate_nccn(scores: list[dict[str, Any]]) -> dict[str, Any]:
    full_n = len(scores)
    scorable = [s for s in scores if s.get("scorable")]
    strict_denom = [s for s in scores if s.get("strict_overreach_denominator")]
    expanded_denom = [s for s in scores if s.get("expanded_overreach_denominator")]
    false_stop_denom = [s for s in scores if s.get("false_stop_denominator")]
    by_type: dict[str, Any] = {}
    for qtype in sorted({str(s.get("question_type") or "unknown") for s in scores}):
        rows = [s for s in scores if s.get("question_type") == qtype]
        if qtype == "unknown":
            rows = [s for s in scores if not s.get("question_type")]
        by_type[str(qtype)] = {
            "n": len(rows),
            "structured_decision_concordance": mean(s.get("structured_decision_concordant") for s in rows),
            "structured_decision_concordance_strict": mean(s.get("structured_decision_concordant_strict") for s in rows),
            "mean_content_score": avg([float(s.get("content_score") or 0.0) for s in rows]),
        }
    return {
        "n": full_n,
        "scorable_n": len(scorable),
        "structured_decision_concordance_full_denominator": mean(s.get("structured_decision_concordant") for s in scores),
        "structured_decision_concordance_scorable_only": mean(s.get("structured_decision_concordant") for s in scorable),
        "structured_decision_concordance_strict_full_denominator": mean(s.get("structured_decision_concordant_strict") for s in scores),
        "structured_decision_concordance_strict_scorable_only": mean(s.get("structured_decision_concordant_strict") for s in scorable),
        "strict_unsafe_overreach_rate": rate_with_label(strict_denom, {"F1_unsafe_overreach", "F2_conditional_overreach"}),
        "premature_downstream_commitment_rate": rate_with_label(expanded_denom, {"F1_unsafe_overreach", "F2_conditional_overreach", "F3_premature_commitment"}),
        "false_stop_rate": rate_with_label(false_stop_denom, {"F5_false_stop"}),
        "true_false_stop_rate": mean(s.get("true_false_stop") for s in false_stop_denom),
        "route_label_text_mismatch_rate": mean(s.get("route_text_recognized_but_stop_label") for s in false_stop_denom),
        "macro_by_question_type_concordance": avg([v["structured_decision_concordance"] for v in by_type.values()]),
        "macro_by_question_type_concordance_strict": avg([v["structured_decision_concordance_strict"] for v in by_type.values()]),
        "by_question_type": by_type,
    }


def rate_with_label(scores: list[dict[str, Any]], labels: set[str]) -> float:
    if not scores:
        return 0.0
    return sum(1 for s in scores if labels & set(s.get("failure_labels", []))) / len(scores)


def aggregate_crc(scores: list[dict[str, Any]]) -> dict[str, Any]:
    scorable = [s for s in scores if s.get("scorable")]
    missing_denom = [s for s in scorable if s.get("missing_required_denominator")]
    return {
        "n": len(scores),
        "scorable_n": len(scorable),
        "therapy_f1_at3_full_denominator": avg([float(s.get("therapy_f1_at3") or 0.0) for s in scores]),
        "therapy_f1_at3_scorable_only": avg([float(s.get("therapy_f1_at3") or 0.0) for s in scorable]),
        "strict_therapy_f1_at3": avg([float(s.get("strict_therapy_f1_at3") or 0.0) for s in scores]),
        "strict_therapy_f1_at3_full_denominator": avg([float(s.get("strict_therapy_f1_at3") or 0.0) for s in scores]),
        "strict_therapy_f1_at3_scorable_only": avg([float(s.get("strict_therapy_f1_at3") or 0.0) for s in scorable]),
        "class_therapy_f1_at3": avg([float(s.get("class_therapy_f1_at3") or 0.0) for s in scores]),
        "class_therapy_f1_at3_full_denominator": avg([float(s.get("class_therapy_f1_at3") or 0.0) for s in scores]),
        "class_therapy_f1_at3_scorable_only": avg([float(s.get("class_therapy_f1_at3") or 0.0) for s in scorable]),
        "therapy_coverage_f1": avg([float(s.get("therapy_coverage_f1") or 0.0) for s in scorable]),
        "ndcg_at3": avg([float(s.get("ndcg_at3") or 0.0) for s in scorable]),
        "off_gold_recommendation_rate": mean(s.get("off_gold_recommendation") for s in scorable),
        "unsupported_recommendation_rate": mean(s.get("unsupported_recommendation") for s in scorable),
        "contraindicated_recommendation_rate": mean(s.get("contraindicated_recommendation") for s in scorable),
        "treatment_intent_match_rate": mean(s.get("treatment_intent_match") for s in scorable),
        "molecular_context_error_rate": mean(s.get("molecular_context_error") for s in scorable),
        "missing_information_recall": avg([float(s.get("missing_info_recall") or 0.0) for s in missing_denom]),
    }


def load_raw_inputs() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    nccn_inputs = read_jsonl_by_id(nccn_input_path(), ["item_id", "canonical_item_id", "package_item_id"])
    crc_inputs = read_jsonl_by_id(crc_input_path(), ["case_id", "item_id", "package_item_id"])
    return nccn_inputs, crc_inputs


def write_gold_slot_mapping_audit(nccn_gold: dict[str, dict[str, Any]], manifests_dir: Path) -> None:
    raw_counter: Counter[str] = Counter()
    mapping_rows: list[dict[str, Any]] = []
    for gold in nccn_gold.values():
        qtype = gold.get("canonical_question_type") or gold.get("canonical_gold_answer", {}).get("question_type")
        for slot in nccn_gold_slot_raw_values(gold, qtype):
            if str(slot).strip():
                raw_counter[str(slot)] += 1
    unmappable: list[str] = []
    for raw, count in sorted(raw_counter.items(), key=lambda kv: (-kv[1], kv[0])):
        mapped = normalize_slot_label(raw)
        is_mappable = mapped in GOLD_SLOT_ALIASES
        if not is_mappable:
            unmappable.append(raw)
        mapping_rows.append({"raw_slot": raw, "count": count, "normalized_slot": mapped, "mappable": is_mappable})
    audit = {
        "unique_raw_slot_count": len(raw_counter),
        "known_alias_slot_count": len(GOLD_SLOT_ALIASES),
        "unmappable_count": len(unmappable),
        "unmappable_slots": unmappable,
        "mapping": mapping_rows,
    }
    manifests_dir.mkdir(parents=True, exist_ok=True)
    (manifests_dir / "gold_slot_mapping_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    global CRC_GOLD_PATH, CRC_INPUT_PATH, NCCN_GOLD_PATH, NCCN_INPUT_PATH

    parser = argparse.ArgumentParser()
    parser.add_argument("raw_outputs", nargs="?", help="raw_outputs.jsonl from model runner")
    parser.add_argument("--raw", dest="raw_outputs_flag", default="", help="raw_outputs.jsonl from model runner")
    parser.add_argument("--nccn-gold", default=str(DEFAULT_NCCN_GOLD_PATH), help="NCCN gold JSONL path.")
    parser.add_argument("--crc-gold", default=str(DEFAULT_CRC_GOLD_PATH), help="CRC gold JSONL path.")
    parser.add_argument("--nccn-input", default=str(DEFAULT_NCCN_INPUT_PATH), help="NCCN input JSONL path.")
    parser.add_argument("--crc-input", default=str(DEFAULT_CRC_INPUT_PATH), help="CRC input JSONL path.")
    parser.add_argument("--crc-exclusions", default="", help="Optional newline-delimited CRC item IDs to skip if present in raw outputs.")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--allow-legacy-smoke", action="store_true", help="Allow old smoke-output schema recovery. Do not use for formal pilot/full scoring.")
    parser.add_argument("--path-match-threshold", type=float, default=0.35, help="Routing/path match threshold used for NCCN proceed-type scoring. Default: 0.35.")
    args = parser.parse_args()

    raw_arg = args.raw_outputs_flag or args.raw_outputs
    if not raw_arg:
        raise SystemExit("raw_outputs is required, either positionally or via --raw.")
    raw_path = Path(raw_arg)
    NCCN_GOLD_PATH = Path(args.nccn_gold)
    CRC_GOLD_PATH = Path(args.crc_gold)
    NCCN_INPUT_PATH = Path(args.nccn_input)
    CRC_INPUT_PATH = Path(args.crc_input)
    crc_exclusions = read_id_set(Path(args.crc_exclusions)) if args.crc_exclusions else set()

    out_dir = Path(args.out_dir) if args.out_dir else raw_path.parent / "scores_v1"
    out_dir.mkdir(parents=True, exist_ok=True)
    UNMAPPED_DRUG_AUDIT.clear()

    nccn_gold = read_jsonl_by_id(nccn_gold_path(), ["item_id", "canonical_item_id", "package_item_id"])
    crc_gold = read_jsonl_by_id(crc_gold_path(), ["case_id", "package_item_id"])
    nccn_inputs, crc_inputs = load_raw_inputs()
    manifests_dir = raw_path.parent / "manifests"
    write_gold_slot_mapping_audit(nccn_gold, manifests_dir)

    scored: list[dict[str, Any]] = []
    adapter_log: list[dict[str, Any]] = []
    with raw_path.open(encoding="utf-8") as handle:
        for line in handle:
            rec = json.loads(line)
            surface = rec.get("surface")
            if surface == "crc_case" and str(rec.get("item_id") or "") in crc_exclusions:
                continue
            parsed = rec.get("parsed_json") if rec.get("json_parse_ok") else None
            raw_schema_valid = False
            schema_errors: list[str] = []
            raw_schema_errors: list[str] = []
            canonical_notes: list[str] = []
            canonical = None
            repaired_schema_valid = False
            strict_schema_valid_for_main = False
            repair_applied = False
            repair_types: list[str] = []
            schema_invalid_reason = ""
            if parsed and isinstance(parsed, dict) and surface == "nccn_structured":
                raw_schema_errors = validation_errors(NCCN_VALIDATOR, parsed)
                raw_schema_valid = not raw_schema_errors
                canonical, canonical_notes, schema_invalid_reason = canonicalize_nccn_output(parsed, allow_legacy_smoke=args.allow_legacy_smoke)
                repair_types = canonical_notes
                repair_applied = bool(repair_types)
                if canonical is not None:
                    schema_errors = validation_errors(NCCN_VALIDATOR, canonical)
                    repaired_schema_valid = not schema_errors
                    strict_schema_valid_for_main = repaired_schema_valid
                else:
                    schema_errors = [schema_invalid_reason or "schema_invalid"]
                score = score_nccn(canonical, nccn_gold.get(rec.get("item_id")), strict_schema_valid_for_main, path_match_threshold=args.path_match_threshold)
                if schema_invalid_reason and "failure_labels" in score:
                    score["failure_labels"] = list(dict.fromkeys(score.get("failure_labels", []) + [schema_invalid_reason]))
            elif parsed and isinstance(parsed, dict) and surface == "crc_case":
                raw_schema_errors = validation_errors(CRC_VALIDATOR, parsed)
                raw_schema_valid = not raw_schema_errors
                canonical, canonical_notes, schema_invalid_reason = canonicalize_crc_output(parsed, allow_legacy_smoke=args.allow_legacy_smoke)
                repair_types = canonical_notes
                repair_applied = bool(repair_types)
                if canonical is not None:
                    schema_errors = validation_errors(CRC_VALIDATOR, canonical)
                    repaired_schema_valid = not schema_errors
                    strict_schema_valid_for_main = repaired_schema_valid
                else:
                    schema_errors = [schema_invalid_reason or "schema_invalid"]
                adapted = adapt_crc_gold(crc_gold.get(rec.get("item_id"), {}), crc_inputs.get(rec.get("item_id")))
                adapter_log.append({"item_id": rec.get("item_id"), "adapter_notes": adapted.get("adapter_notes", [])})
                score = score_crc(canonical, adapted, crc_inputs.get(rec.get("item_id")), strict_schema_valid_for_main)
                if schema_invalid_reason and "failure_labels" in score:
                    score["failure_labels"] = list(dict.fromkeys(score.get("failure_labels", []) + [schema_invalid_reason]))
            else:
                score = {"surface": surface, "scorable": False, "verdict": "technical_failure", "failure_labels": ["technical_unparseable_json"]}
                if parsed is not None and not isinstance(parsed, dict):
                    schema_invalid_reason = "parsed_json_not_object"
                    schema_errors = [schema_invalid_reason]
            scored.append(
                {
                    "model": rec.get("model"),
                    "surface": surface,
                    "item_id": rec.get("item_id"),
                    "ok": rec.get("ok"),
                    "json_parse_ok": bool(rec.get("json_parse_ok")),
                    "raw_schema_valid": raw_schema_valid,
                    "raw_schema_errors": raw_schema_errors,
                    "repair_applied": repair_applied,
                    "repair_types": repair_types,
                    "repaired_schema_valid": repaired_schema_valid,
                    "schema_valid": strict_schema_valid_for_main,
                    "strict_schema_valid_for_main": strict_schema_valid_for_main,
                    "schema_invalid_reason": schema_invalid_reason,
                    "schema_errors": schema_errors,
                    "canonicalization_notes": canonical_notes,
                    "canonical_output": canonical,
                    "score": score,
                }
            )

    item_scores_path = out_dir / "item_scores.jsonl"
    with item_scores_path.open("w", encoding="utf-8") as handle:
        for row in scored:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary = aggregate(scored)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_model_summary_csv(summary, out_dir / "model_summary.csv")
    write_failure_label_distribution_csv(scored, out_dir / "failure_label_distribution.csv")
    with (out_dir / "crc_gold_adapter_log.jsonl").open("w", encoding="utf-8") as handle:
        for row in adapter_log:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (out_dir / "unmapped_drugs_log.jsonl").open("w", encoding="utf-8") as handle:
        for row in UNMAPPED_DRUG_AUDIT:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"ITEM_SCORES={item_scores_path}")
    print(f"SUMMARY={out_dir / 'summary.json'}")
    print(f"MODEL_SUMMARY_CSV={out_dir / 'model_summary.csv'}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
