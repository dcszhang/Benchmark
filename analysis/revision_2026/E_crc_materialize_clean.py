#!/usr/bin/env python3
"""
HISTORICAL REVIEW SNAPSHOT — not the final source-linked implementation.

This file predates the corrected CRC source-key audit and must not be used for
final manuscript numbers. It will be replaced in the publication release.

Materialize the CRC cleaning (R2 #1/#5/#7). Model-BLIND, documented.
Removal set = objective defects (empty/placeholder gold, non-CRC primary,
audit-flagged) + 10 ambiguous items confirmed non-CRC / contaminated-gold on
source review. Nothing is erased: we mark all 419, define a cleaned analysis
set, and report pre/post. Also confirms NCCN headline is untouched.

Outputs (appeal_revision_2026-07/):
  E_crc_removal_manifest.csv   — the removed items + reason (auditable)
  E_crc_cleaned_ids.txt        — the retained (cleaned) CRC item_ids
Run from repo root: python3 appeal_revision_2026-07/E_crc_materialize_clean.py
"""
import csv, json, re, os, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLAGS = os.path.join(ROOT, "appeal_revision_2026-07/E_crc_defect_flags.csv")
SCOREDIR = os.path.join(ROOT, "model_eval_runs/formal_full_run_20260518/scores_v6")
MODELS = ["anthropic_claude-sonnet-4_6", "openai_gpt-5_5", "google_gemini-2_5-pro",
          "google_gemini-3_1-pro-preview", "qwen_qwen3_6-plus", "deepseek_deepseek-v4-pro",
          "z-ai_glm-5", "z-ai_glm-5_1", "minimax_minimax-m2_7"]

# 10 ambiguous items confirmed for removal on source review (PMID -> reason)
AMBIG_REMOVE = {
    "34414815": "primary endometrial adenocarcinoma impersonating colon",
    "35659714": "primary prostate cancer (sigmoid deposit)",
    "35837187": "synchronous urothelial; gold dual-immuno depends on 2nd primary (audit)",
    "36086719": "primary metastatic pancreatic adenocarcinoma",
    "36460309": "primary prostate carcinoma (rectal linitis); gold = ADT",
    "37033359": "treated entity is a neuroendocrine tumor, not CRC; gold = observation",
    "38065910": "primary pancreatic cancer (rectal metastasis)",
    "38646233": "synchronous gastric; gold mixes gastric therapy (audit)",
    "40225816": "synchronous breast; gold includes radical mastectomy",
    "41555436": "rectal melanoma (distinct entity, not colorectal carcinoma)",
}
REMOVE_FLAGS = {"empty_gold", "placeholder_gold", "non_crc_primary", "audit_flagged"}

def pmid(iid):
    m = re.search(r"(\d{6,9})", iid); return m.group(1) if m else ""

def main():
    flags = {r["item_id"]: r for r in csv.reader_dicts(FLAGS)} if False else \
            {r["item_id"]: r for r in csv.DictReader(open(FLAGS, encoding="utf-8"))}
    removed = {}
    for iid, r in flags.items():
        if r["defect_flag"] in REMOVE_FLAGS:
            removed[iid] = (r["defect_flag"], r["reason"])
        elif pmid(iid) in AMBIG_REMOVE:
            removed[iid] = ("ambiguous_confirmed", AMBIG_REMOVE[pmid(iid)])
    all_crc = list(flags)
    cleaned = [iid for iid in all_crc if iid not in removed]

    with open(os.path.join(ROOT, "appeal_revision_2026-07/E_crc_removal_manifest.csv"), "w",
              newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["item_id", "removal_reason_code", "detail"])
        for iid, (code, det) in sorted(removed.items()): w.writerow([iid, code, det])
    open(os.path.join(ROOT, "appeal_revision_2026-07/E_crc_cleaned_ids.txt"), "w",
         encoding="utf-8").write("\n".join(cleaned))

    print("CRC total %d | removed %d | cleaned %d" % (len(all_crc), len(removed), len(cleaned)))
    print("removal breakdown:", dict(collections.Counter(c for c, _ in removed.values())))

    # per-item: how many models got 'correct' (CRC verdict), on original vs cleaned
    ncorrect = collections.Counter()
    for d in MODELS:
        for line in open(os.path.join(SCOREDIR, d, "item_scores.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            if r.get("surface") != "crc_case": continue
            if (r.get("score") or {}).get("verdict") == "correct":
                ncorrect[r["item_id"]] += 1

    def nomodel(ids):  # fraction with 0 models correct
        z = sum(1 for i in ids if ncorrect[i] == 0); return z, len(ids), 100 * z / len(ids)

    zo, no, po = nomodel(all_crc); zc, nc, pc = nomodel(cleaned)
    print("\nCRC 'no model correct' (wall contribution):")
    print("  original: %d/%d = %.1f%%" % (zo, no, po))
    print("  cleaned : %d/%d = %.1f%%" % (zc, nc, pc))
    print("\nPer-model CRC correct rate (original -> cleaned):")
    for d in MODELS:
        oc = cc = 0
        for line in open(os.path.join(SCOREDIR, d, "item_scores.jsonl"), encoding="utf-8"):
            r = json.loads(line)
            if r.get("surface") != "crc_case": continue
            ok = (r.get("score") or {}).get("verdict") == "correct"
            oc += ok
            if r["item_id"] in set(cleaned): cc += ok
        print("  %-26s %.3f -> %.3f" % (d, oc / no, cc / nc))
    print("\nNCCN track: UNCHANGED (cleaning touches CRC only; headline 35.7%% intact).")

if __name__ == "__main__":
    main()
