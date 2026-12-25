# ODBB — Oncology Decision Boundary Benchmark

Companion code and minimal underlying dataset for:

> Zhang S., Li J., Chen W., Bao Z., Wang Y. **"ODBB: a benchmark for evaluating large language models at decision points in oncology guidelines."**

ODBB evaluates whether large language models (LLMs) can identify which missing clinical variables govern the next guideline branch, place a patient case onto the applicable guideline pathway, and judge when to defer versus proceed.

## What this repository contains

- **`scorer/`** — Fixed-rule Python scorer (`score_model_outputs.py`), error-label definitions (`failure_labels.py`), and synthetic unit tests (`scorer/tests/`). Uses IDF-weighted token recall for pathway wording matching and zero LLM-as-judge components.
- **`pipeline/`** — Eight-stage case-generation workflow (`pipeline/scripts/`, `pipeline/workflows/`, `pipeline/skill/`) for converting clinical practice guideline flowcharts into structured decision-point test cases.
- **`schemas/`** — Structured JSON response format specification (`schema_nccn.json`) and 28-category clinical variable taxonomy.
- **`data/`** — Minimal underlying dataset (CC BY 4.0) containing **zero NCCN copyrighted text**, sufficient to reproduce every main statistic, table, and figure in the manuscript:
  - `data/sanitized_scores/<model>/item_scores_sanitized.jsonl`: Sanitized case-level scores for all 9 evaluated models across all 1,584 retained ODBB cases (14,256 rows; all NCCN reference text, prompts, and gold fields stripped).
  - `data/manifests/`: `case_manifest_1584.csv`, `workspace_domain_map_69.csv` (69 guideline workspaces across 62 oncology topics and 11 clinical domains), `model_configurations.json` (exact OpenRouter identifiers and recorded runtime settings), and `excluded_reference_items.json`.
  - `data/clinician_validation/`: `reference_audit_243.csv` (243-case stratified reference audit), `targeted_zero_correct_audit_77.csv` (77-case targeted audit), and `scorer_adjudication_194.csv` (194 retained ODBB cases, 219 assigned / 215 evaluable scorer–clinician ratings).
  - `data/results/`: Complete 36-pair workspace sign-flip permutation tables (`pairwise_comparisons_primary_36pairs.csv`, `pairwise_comparisons_strict_36pairs.csv`), 11-domain breakdown (`domain_breakdown_11domains.csv`), and threshold sensitivity grid (`threshold_sensitivity_summary.csv`).
- **`analysis/`** — Self-contained reproduction script (`analysis/reproduce_odbb_paper_metrics.py`, standard library only) plus supporting audit and sensitivity scripts.
- **`docs/`** — Taxonomy, scorer design, clinician review protocol, and reproducibility documentation.

## Benchmark at a glance

- **Retained benchmark:** 1,584 guideline-linked clinical decision cases across 69 NCCN guideline workspaces (62 oncology topics, 11 clinical domains; March 2026 snapshot).
- **Comparison subset (`ODBB-Core`):** 941 cases answered correctly by 1 to 8 models under primary scoring (82.6% with positive item–rest discrimination).
- **Evaluated models:** 9 LLMs (5 non-public weights, 4 public weights) queried via OpenRouter (14,256 total responses; 0.3% formatting errors).
- **Clinician validation:** 243-case stratified reference audit (241/243 agreed clinically valid; 2 excluded), 77-case targeted zero-correct audit (0 clinically wrong), and 194-case / 215-evaluable-rating scorer–clinician review (92.6% exact agreement).

## Quickstart

### 1. Reproduce all manuscript metrics from sanitized data (no dependencies required)

```bash
python analysis/reproduce_odbb_paper_metrics.py
```

### 2. Verify the fixed-rule scorer against synthetic fixtures

```bash
pip install -r requirements.txt pytest
pytest scorer/tests/
```

## Third-party NCCN copyright and data exclusions

The underlying oncology guidelines used to generate the 1,584 ODBB test cases and reference answers are third-party copyrighted materials owned by the **National Comprehensive Cancer Network (NCCN)** (*NCCN Clinical Practice Guidelines in Oncology*, March 2026 snapshot). Because NCCN prohibits public redistribution of guideline content without written permission, **no NCCN guideline PDFs, NCCN-derived test cases, NCCN reference answers, or NCCN text excerpts are included in this repository**.

- Obtain guidelines directly from NCCN: https://www.nccn.org/guidelines/
- Request NCCN reuse or licensing permissions: https://www.nccn.org/permissions (`permissionrequest@nccn.org`)
- The authors confirm that they had no special access privileges to the NCCN guidelines that other researchers would not have.

Researchers who obtain access to NCCN guidelines (or other clinical practice guidelines such as ESMO, FIGO, or NICE) can run the open-source workflow in `pipeline/` to regenerate candidate cases; newly generated cases require clinical review before benchmarking.

## Licenses

- **Code** (`scorer/`, `pipeline/`, `schemas/`, `analysis/`, `examples/`): MIT License (`LICENSE-CODE`)
- **Author-generated data** (`data/`): Creative Commons Attribution 4.0 International (`LICENSE-DATA`)

NCCN guidelines and any user-regenerated NCCN-derived items remain subject to NCCN's terms and are not covered by `LICENSE-DATA`.

## Citation

See [`CITATION.cff`](CITATION.cff) for machine-readable citation metadata.

## Contact

Corresponding authors: Zhiwei Bao (`zwbao1996@zju.edu.cn`), Yu YoSean Wang (`yosean4desci@gmail.com`).
