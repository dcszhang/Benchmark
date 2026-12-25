# Changelog

## 2.0.0 — 2026-12-25
- Aligned repository title, documentation, and metadata (`README.md`, `CITATION.cff`) with the revised manuscript *"ODBB: a benchmark for evaluating large language models at decision points in oncology guidelines."*
- Published the complete NCCN-text-free minimal underlying dataset under CC BY 4.0 in `data/`:
  - Sanitized case-level scores for all 9 evaluated models across all 1,584 retained ODBB cases (`data/sanitized_scores/`);
  - Structural manifests for all 1,584 cases, 69 guideline workspaces (62 topics, 11 clinical domains), 2 reference-excluded items, and recorded model runtime configurations (`data/manifests/`);
  - De-identified clinician audit and scorer-review tables (`data/clinician_validation/`: 243-case reference audit, 77-case targeted audit, 194-case / 215-evaluable-rating scorer review);
  - Complete 36-pair primary and strict permutation tables, 11-domain breakdown, and threshold sensitivity summary (`data/results/`).
- Added standalone standard-library reproduction script `analysis/reproduce_odbb_paper_metrics.py` verifying every reported headline statistic directly from `data/`.
- Restored IDF-weighted token recall (`idf_path_candidate_score`) in `scorer/score_model_outputs.py` to match the manuscript Methods and saved scores, removed duplicate historical alias `F6_overcautious`, and hardened `drug_class_table` import fallback.

## 1.0.0 — 2026-06-02
- Initial public release of the deterministic scorer, eight-stage generation workflow, JSON schemas, and synthetic test fixtures.
