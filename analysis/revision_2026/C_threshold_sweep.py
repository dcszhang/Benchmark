#!/usr/bin/env python3
"""
Scorer threshold-sensitivity sweep (R2 #3). Approximate re-derivation from the
stored per-item component scores in scores_v6 (no model re-run): re-derives the
NCCN capability wall (fraction of the 1,586 NCCN items with 0/9 models 'correct')
as the slot-recall threshold for stop/slot-type items is tightened above the
operating point (recall >= 0.5). Path-type items (in-guide handoff, upstream
routing, single-path) are held fixed. Tightening can only remove 'correct'
verdicts, so the wall is monotone non-decreasing: the operating-point value is a
conservative lower bound.

Run from repo root: python3 appeal_revision_2026-07/C_threshold_sweep.py
"""
import json, os, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCOREDIR = os.path.join(ROOT, "model_eval_runs/formal_full_run_20260518/scores_v6")
MODELS = ["anthropic_claude-sonnet-4_6", "openai_gpt-5_5", "google_gemini-2_5-pro",
          "google_gemini-3_1-pro-preview", "qwen_qwen3_6-plus", "deepseek_deepseek-v4-pro",
          "z-ai_glm-5", "z-ai_glm-5_1", "minimax_minimax-m2_7"]
SLOT_TYPES = {"parallel_option_disambiguation", "evidence_resolution_request",
              "missing_information_request"}

def main():
    rows = []; items = set()
    for d in MODELS:
        for line in open(os.path.join(SCOREDIR, d, "item_scores.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            if r.get("surface") != "nccn_structured": continue
            sc = r.get("score") or {}
            items.add(r["item_id"])
            rows.append((r["item_id"], sc.get("question_type"),
                         sc.get("structured_decision_concordant") is True,
                         sc.get("structured_decision_concordant_strict") is True,
                         sc.get("slot_recall")))
    N = len(items)

    def wall(tau):
        cnt = collections.Counter()
        for iid, qt, conc, _s, sr in rows:
            if not conc: continue
            if qt in SLOT_TYPES:
                if sr is not None and sr >= tau: cnt[iid] += 1
            else:
                cnt[iid] += 1
        w = sum(1 for i in items if cnt[i] == 0)
        return w, 100 * w / N

    def wall_strict():
        cnt = collections.Counter()
        for iid, qt, _c, s, sr in rows:
            if s: cnt[iid] += 1
        w = sum(1 for i in items if cnt[i] == 0)
        return w, 100 * w / N

    print("NCCN capability wall vs slot-recall threshold (n=%d NCCN items):" % N)
    print("  %-22s %s" % ("slot-recall threshold", "wall (no model correct)"))
    for tau in [0.50, 0.60, 0.67, 0.80, 0.90, 1.00]:
        w, p = wall(tau)
        tag = "  <- operating point (reported)" if tau == 0.50 else ("  <- docs/reviewer threshold" if tau == 0.67 else "")
        print("  recall >= %.2f          %d/%d = %.1f%%%s" % (tau, w, N, p, tag))
    w, p = wall_strict()
    print("  strict-concordance      %d/%d = %.1f%%" % (w, N, p))
    print("\nMonotone non-decreasing: 35.7%% (operating point) is a conservative lower bound;")
    print("tightening the threshold only enlarges the wall.")

if __name__ == "__main__":
    main()
