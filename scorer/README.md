# scorer/

This directory contains the deterministic scorer used for ODBB model-output evaluation.

## Files

- `score_model_outputs.py` scores raw model-output JSONL files.
- `failure_labels.py` defines the public failure-label taxonomy.
- `crc_drug_classes.json` stores the CRC drug-class dictionary used by the scorer.
- `drug_class_table.py` is the lightweight runtime adapter for the drug-class dictionary.
- `tests/` contains synthetic fixtures that exercise the scoring labels without using benchmark items.

## Usage

```bash
python scorer/score_model_outputs.py --raw path/to/raw_outputs.jsonl --out-dir scores/
```

The scorer is deterministic: it validates model JSON, canonicalizes allowed schema repairs, applies rule-based scoring logic, and writes item-level scores plus aggregate summaries.

The public taxonomy comprises 11 active clinical failure labels and 2
technical labels. The historical `F6_overcautious` alias duplicated
`F5_false_stop` and is not emitted by the current scorer.
