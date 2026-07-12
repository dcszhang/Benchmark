# Revision analyses (npj Digital Medicine appeal, 2026)

Reproducible scripts underlying the revised manuscript:
- `contamination_analysis.py` — cross-model recency + date-stratified contamination (Supplementary S8)
- `C_threshold_sweep.py` — scorer threshold sensitivity / conservative lower bound (Supplementary S10)
- `E_gold_audit_sample.py`, `E_gold_audit_analyze.py` — full-benchmark clinician gold audit, weighted kappa (Supplementary S9)
- `E_crc_defect_flags.py`, `E_crc_materialize_clean.py` — CRC-track defect flagging and cleaning (Supplementary S9)

These run against the per-item scoring output and gold released with this repository (populated upon publication) or against the authors' scoring run. Paths at the top of each script may need adjusting to your local layout.
