# Reproducibility

## 1. Reproducing All Reported Manuscript Metrics (No NCCN Files Needed)

All reported model accuracies, pairwise divergences, shared failures, post-deferral omission rates, dual-denominator action rates, ODBB-Core discrimination metrics, 11-domain breakdowns, threshold sensitivity sweeps, earlier-edition sensitivity analyses, and clinician validation statistics can be reproduced directly from the sanitized minimal dataset in `data/` using Python 3.10+ (standard library only):

```bash
python analysis/reproduce_odbb_paper_metrics.py
```

## 2. Verifying the Deterministic Scorer

Install the scorer dependencies and run the synthetic unit tests:

```bash
pip install -r requirements.txt pytest
pytest scorer/tests/
```

## 3. Running End-to-End Scoring on Regenerated Cases

Authorized users who obtain NCCN guidelines directly from https://www.nccn.org/guidelines/ (or adapt the workflow in `pipeline/` to another clinical practice guideline) can regenerate candidate cases locally and run the deterministic scorer:

```bash
python scorer/score_model_outputs.py \
  --raw /local/path/raw_outputs.jsonl \
  --nccn-gold /authorized/local/path/nccn_gold.jsonl \
  --out-dir /local/path/scores/<model>/
```

Given identical inputs, schemas, and scorer code, scoring outputs are fully deterministic with zero LLM-as-judge calls. NCCN guideline PDFs, NCCN-derived test cases, and NCCN reference answers remain external to this repository due to NCCN third-party copyright restrictions (https://www.nccn.org/permissions).
