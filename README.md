# Benchmark - Safety-Multidimensional Treatment Benchmark (SMTB)

Companion repository for "Forty-two percent of oncology decision points defeat all frontier LLMs: mapping a collective capability boundary in clinical reasoning" (Zhang et al., *npj Digital Medicine*, 2026).

## What this contains

- **`scorer/`** - the deterministic scoring engine with 14 typed failure labels (no LLM-as-judge, bit-for-bit reproducible)
- **`pipeline/`** - the benchmark generation pipeline (NCCN guideline workspaces and colorectal cancer case reports to structured decision items), including a packaged build-time skill (`pipeline/skill/`) and workflow documentation (`pipeline/workflows/`)
- **`docs/`** - method documentation: failure taxonomy, question-type taxonomy, scorer design, reproducibility, clinician adjudication protocol
- **`data/`** - 2,005 benchmark items, raw outputs of nine frontier LLMs, two-wave clinician validation records
- **`analysis/`** - paper figure/table reproduction scripts
- **`examples/`** - end-to-end usage examples

## At a glance

- 2,005 scorable clinical decision points (1,586 NCCN + 419 CRC)
- 14 typed failure labels, fully deterministic scorer (zero LLM-as-judge)
- 9 frontier LLMs evaluated
- 2 waves of independent clinician validation (225-item + 80-item)

## Quickstart

```bash
pip install -r requirements.txt
pytest scorer/tests/
```

For end-to-end scoring against the benchmark items, see `examples/`.

## Citation

If you use this benchmark or the scorer, please cite:

> Zhang S., Li J., Chen W., Bao Z., Wang Y. "Forty-two percent of oncology decision points defeat all frontier LLMs: mapping a collective capability boundary in clinical reasoning." *npj Digital Medicine* (2026).

See `CITATION.cff` for machine-readable citation metadata.

## License

- **Code** (`scorer/`, `pipeline/`, `analysis/`, `examples/`): Apache-2.0 (`LICENSE-CODE`)
- **Data** (`data/`): CC-BY-NC-4.0 (`LICENSE-DATA`)

## Contact

Corresponding authors: zwbao1996@zju.edu.cn, yosean4desci@gmail.com
