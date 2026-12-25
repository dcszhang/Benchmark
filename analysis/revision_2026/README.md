# Revision analyses (npj Digital Medicine appeal, 2026)

Review-stage analysis scripts accompanying the revised manuscript:
- `contamination_analysis.py` — historical review-stage contamination/recency snapshot; its CRC item-ID lookup is superseded by the final source-linked implementation
- `C_threshold_sweep.py` — scorer threshold sensitivity / conservative lower bound (Supplementary S10)
- `E_gold_audit_sample.py`, `E_gold_audit_analyze.py` — full-benchmark clinician gold audit, weighted kappa (Supplementary S9)
- `E_crc_defect_flags.py`, `E_crc_materialize_clean.py` — historical review-stage CRC-cleaning snapshots, superseded by the final source-linked audit

The three scripts explicitly marked as historical above must not be used to
reproduce final manuscript numbers. They remain only to document the review
history and will be replaced by the finalized source-linked implementations in
the publication release.

These scripts require study inputs that are not stored in the review-stage
public repository. Eligible author-produced inputs and the finalized
source-linked CRC audit implementation are planned for release upon
publication. NCCN-derived items, NCCN gold answers, NCCN source PDFs, and
third-party article full text remain excluded. Editors and referees may use the
authors' confidential review environment.
