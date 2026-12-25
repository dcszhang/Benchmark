# analysis/

Analysis and reproduction scripts accompanying the ODBB manuscript.

- **`reproduce_odbb_paper_metrics.py`** — Primary self-contained script (Python 3.10+ standard library only) that reads the sanitized minimal underlying dataset in `../data/` and reproduces every headline statistic reported in the manuscript, including 9-model accuracy, top-2 case divergence, shared failures, post-deferral variable omission, dual-denominator act-or-ask rates, ODBB-Core discrimination, earlier-edition sensitivity, and clinician validation agreement.
- **`revision_2026/`** — Supporting historical audit and sensitivity scripts archived for provenance.

NCCN-derived test cases and reference answers are not distributed in this repository due to NCCN copyright restrictions; authorized users may regenerate them locally using `../pipeline/`.
