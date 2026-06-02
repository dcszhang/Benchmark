# Reproducibility

## Reproducing the Scorer

Install the Python dependencies and run the scorer test suite:

```bash
pip install -r requirements.txt
pytest scorer/tests/
```

To score model outputs:

```bash
python scorer/score_model_outputs.py \
  --raw data/raw_model_outputs/<model>/raw_outputs.jsonl \
  --nccn-gold data/benchmark/gold_standard.jsonl \
  --crc-gold data/benchmark/gold_standard.jsonl \
  --out-dir scores/<model>/
```

The scorer writes item-level scores, model summaries, failure-label distributions, adapter logs, and unmapped-drug audit logs. Given the same inputs, schemas, scorer file, and drug-class table, outputs are deterministic.

## Reproducing Full Paper Results

Reproducing the full paper results requires the full data archive linked from the paper's Data Availability statement.
