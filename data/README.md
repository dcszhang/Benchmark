# data/

Minimal underlying dataset for the ODBB manuscript, released under **CC BY 4.0** (`LICENSE-DATA`). Every file in this directory has been stripped of NCCN copyrighted text, case prompts, reference answers, and free-text model outputs, while preserving all numeric and categorical fields required to reproduce every reported statistic, table, and figure.

## Released files

- **`sanitized_scores/<model>/item_scores_sanitized.jsonl`** — Sanitized case-level score records for all 9 evaluated LLMs across all 1,584 retained ODBB cases (14,256 total rows). Retains verdicts, decision alignment, action flags, slot coverage, pathway-match scores, and error labels; strips all gold fields, matched pathway strings, and free text.
- **`manifests/case_manifest_1584.csv`** — Item-level structural metadata for the 1,584 retained cases (`item_id`, `workspace_id`, `topic_id`, `clinical_domain`, `is_earlier_2025_edition`, `capability`, `task_type`, `n_models_correct_primary`, `n_models_correct_strict`, `in_odbb_core`).
- **`manifests/workspace_domain_map_69.csv`** — Mapping of all 69 NCCN guideline workspaces to 62 oncology topics and 11 clinical domains, with case counts across the 5 task types.
- **`manifests/model_configurations.json`** — Exact OpenRouter model identifiers, release months, weight availability, decoding parameters (`temperature=0`, `top_p=1`, `max_tokens=8192`), recorded reasoning parameters, and technical formatting-error counts (`T1`/`T2`).
- **`manifests/excluded_reference_items.json`** — Record of the 2 cases excluded following the 243-case clinician reference audit (`1,586 -> 1,584`).
- **`clinician_validation/reference_audit_243.csv`** — Paired ratings from two oncologists on the 243-case stratified reference audit (clinical validity and guideline traceability, without free-text notes).
- **`clinician_validation/targeted_zero_correct_audit_77.csv`** — Paired ratings from two oncologists on the 77-case targeted audit of zero-correct cases.
- **`clinician_validation/scorer_adjudication_194.csv`** — Scorer–clinician review outcomes across the 194 retained ODBB cases (219 assigned ratings, 25 shared cases, 215 evaluable ratings).
- **`results/pairwise_comparisons_primary_36pairs.csv`** & **`results/pairwise_comparisons_strict_36pairs.csv`** — Complete 36-pair whole-workspace sign-flip permutation tests with Holm adjustment.
- **`results/domain_breakdown_11domains.csv`** — Domain-level accuracy, zero-correct rates, Capability A / distinguishing-pathway accuracy, and Capability B accuracy across all 11 clinical domains.
- **`results/threshold_sensitivity_summary.csv`** — Sensitivity analysis across pathway-matching cutoffs (`0.20–0.67`), variable-coverage cutoffs (`50%–100%`), and strict one-to-one matching.

## Permanently excluded third-party materials

- NCCN guideline PDFs or text excerpts (`https://www.nccn.org/guidelines/`);
- The 1,586 NCCN-derived test case prompts and reference answers;
- Raw model free-text responses or clinician free-text comments that may quote guideline phrases;
- Any third-party full-text case reports.

To reproduce all manuscript metrics directly from this directory, run:

```bash
python analysis/reproduce_odbb_paper_metrics.py
```
