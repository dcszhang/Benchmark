#!/usr/bin/env python3
"""
Full-benchmark gold-audit sampler (R2 #5 / #7 / #1-CRC).
Draws a stratified random sample of the FULL 2,005-item benchmark (not only the
zero-correct subset) for a clinician gold-validity audit, with a frozen seed.

Design (option 甲): ~243 NCCN items allocated proportionally across the six
question types (plus all 3 single-path items) + 100 CRC items = 343 total.
BOTH oncologists rate EVERY sampled item, so weighted kappa is computed on the
full n=343 (fixing the small-overlap problem, R2 #6).

Run from repo root:  python3 appeal_revision_2026-07/E_gold_audit_sample.py
Output: appeal_revision_2026-07/E_gold_audit_sample_manifest.csv
"""
import json, os, csv, random, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNIVERSE = os.path.join(ROOT, "model_eval_runs/formal_full_run_20260518/"
                              "scores_v6/anthropic_claude-sonnet-4_6/item_scores.jsonl")
OUT = os.path.join(ROOT, "appeal_revision_2026-07/E_gold_audit_sample_manifest.csv")
SEED = 42
NCCN_TARGET = 240      # approximate; single-path taken in full on top
CRC_N = 100


def main():
    nccn = collections.defaultdict(list); crc = []
    for line in open(UNIVERSE, encoding="utf-8"):
        r = json.loads(line); sc = r.get("score") or {}
        if r.get("surface") == "nccn_structured":
            qt = (sc.get("question_type") if isinstance(sc, dict) else None) or "unknown"
            nccn[qt].append(r["item_id"])
        elif r.get("surface") == "crc_case":
            crc.append(r["item_id"])

    random.seed(SEED)
    tot = sum(len(v) for v in nccn.values())
    sample = []
    for qt, ids in nccn.items():
        n = len(ids) if "single" in qt else max(1, round(NCCN_TARGET * len(ids) / tot))
        for iid in random.sample(ids, min(n, len(ids))):
            sample.append((iid, "NCCN", qt))
    for iid in random.sample(crc, CRC_N):
        sample.append((iid, "CRC", "crc_case"))
    random.shuffle(sample)

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["audit_row", "item_id", "track", "stratum"])
        for i, (iid, tr, st) in enumerate(sample, 1):
            w.writerow([i, iid, tr, st])

    print("Stratum allocation (seed=%d):" % SEED)
    for k, v in collections.Counter(st for _, _, st in sample).most_common():
        print("  %-32s %d" % (k, v))
    print("TOTAL %d -> %s" % (len(sample), OUT))


if __name__ == "__main__":
    main()
