#!/usr/bin/env python3
"""
HISTORICAL REVIEW SNAPSHOT — not the final source-linked implementation.

This file predates the corrected CRC source-key audit and must not be used for
final manuscript numbers. It will be replaced in the publication release.

CRC-track defect flagging (R2 #1/#5/#7 gold cleaning).
Model-BLIND, source-based. Assigns each of the 419 CRC items a defect flag with
a reason, from (a) the gold structure (empty/placeholder) and (b) the source
case report's primary cancer (cross-cancer extraction). Audit-confirmed items
(from the two oncologists' sheets) are carried with their reason.

Output: appeal_revision_2026-07/E_crc_defect_flags.csv  (all 419, per-item flag)
NOTHING is deleted here — this only produces the flag table for sign-off.
Run from repo root: python3 appeal_revision_2026-07/E_crc_defect_flags.py
"""
import json, ast, re, os, glob, csv, collections
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCORES = os.path.join(ROOT, "model_eval_runs/formal_full_run_20260518/scores_v6/anthropic_claude-sonnet-4_6/item_scores.jsonl")
GOLD = os.path.join(ROOT, "tmp/Case_version/gold.jsonl")
HTMLDIR = os.path.join(ROOT, "benchmark原型/benchmark_paper_base_20260406/case_pipeline/case_colorectal_pipeline")
MAN = os.path.join(ROOT, "appeal_revision_2026-07/E_gold_audit_sample_manifest.csv")
PKG = os.path.join(ROOT, "医生审题包_gold_audit")
OUT = os.path.join(ROOT, "appeal_revision_2026-07/E_crc_defect_flags.csv")

NONCRC = ["prostate", "breast", "endometrial", "duodenal", "duodenum", "pancreat",
          "gastric", "stomach", "pulmonary enteric", "cervical", "ovarian", "urothelial",
          "renal", "melanoma", "thyroid", "hepatocellular", "cholangio", "tailgut",
          "neuroendocrine", "uterine", "esophag", "lung adeno", "small bowel", "appendice"]
CRCW = ["colorectal", "colon ", "colonic", "rectal", "rectum", "sigmoid", "caecum", "cecum"]

def parse(x):
    if isinstance(x, (dict, list)): return x
    try: return ast.literal_eval(x)
    except Exception:
        try: return json.loads(x)
        except Exception: return x

def html_index():
    idx = {}
    for fp in glob.glob(HTMLDIR + "/**/PMID*.html", recursive=True):
        m = re.match(r"PMID(\d+)_", os.path.basename(fp))
        if m and m.group(1) not in idx: idx[m.group(1)] = fp
    return idx

def title_abstract(fp):
    t = open(fp, encoding="utf-8", errors="ignore").read(9000)
    tm = re.search(r'citation_title"?\s+content="([^"]+)"', t)
    title = (tm.group(1) if tm else os.path.basename(fp)).lower()
    # crude abstract: text after </head>, stripped of tags
    body = re.sub(r"<[^>]+>", " ", t[t.find("</head>"):])[:1500].lower() if "</head>" in t else ""
    return title, body

def crc_direction(title, body):
    """Return ('non_crc_primary'|'crc_primary_ok'|'ambiguous', evidence) — source-based only."""
    txt = title + " || " + body
    other = [c for c in NONCRC if c in title] or [c for c in NONCRC if c in body]
    if not other:
        return "crc_primary_ok", ""
    o = other[0]
    # direction cues
    if re.search(r"(rectal|colon\w*|colorectal|sigmoid|rectum)\s+(metasta\w+)\s+(from|of|originating)", txt) \
       or re.search(r"metasta\w+\s+(to|in)\s+the\s+(colon|rectum|sigmoid).{0,40}from", txt) \
       or re.search(o + r"[^.]{0,60}(metasta\w+|to the (colon|rectum|sigmoid))", title):
        return "non_crc_primary", "primary=%s (met to colon/rectum)" % o
    if re.search(r"(colorectal|colon\w*|rectal)\s+(cancer|adenocarcinoma)[^.]{0,60}metasta\w+", txt):
        return "crc_primary_ok", "CRC primary w/ mets"
    # non-CRC cancer named in title, no CRC word in title -> likely non-CRC primary, but flag to check
    if any(c in title for c in NONCRC) and not any(w in title for w in CRCW):
        return "non_crc_primary", "title primary=%s, no CRC term" % o
    return "ambiguous", "non-CRC term '%s' present; direction unclear" % o

def audit_confirmed():
    man = {int(r["audit_row"]): r for r in csv.DictReader(open(MAN, encoding="utf-8"))}
    def rd(f):
        w = load_workbook(os.path.join(PKG, f))["审题表"]; d = {}
        for r in range(3, w.max_row + 1):
            try: sid = int(w.cell(r, 1).value)
            except (TypeError, ValueError): continue
            d[sid] = ((w.cell(r, 6).value or "").strip(), str(w.cell(r, 8).value or "").strip())
        return d
    A, Bd = rd("A_审题表_已审核.xlsx"), rd("B_审题表_已审核.xlsx")
    conf = {}
    for s in man:
        if man[s]["track"] != "CRC": continue
        if A[s][0] == "错误" or Bd[s][0] == "错误":
            conf[man[s]["item_id"]] = (A[s][1] or Bd[s][1])[:120]
    return conf

def main():
    crc_ids = [json.loads(l)["item_id"] for l in open(SCORES, encoding="utf-8")
               if json.loads(l).get("surface") == "crc_case"]
    gold = {json.loads(l)["case_id"]: json.loads(l) for l in open(GOLD, encoding="utf-8")}
    idx = html_index(); conf = audit_confirmed()
    rows = []
    for iid in crc_ids:
        g = gold.get(iid, {}); o = parse(g.get("output")) if g else None
        rec = o.get("recommended") if isinstance(o, dict) else None
        flag, reason = "valid", ""
        if not rec:
            flag, reason = "empty_gold", "no recommended therapy"
        else:
            for r in rec:
                tid = str(r.get("therapy_id", "")) if isinstance(r, dict) else str(r)
                if re.search(r"(therapy_\d|_therapy_|placeholder|TODO|^[A-Z]{2,6}_\d)", tid):
                    flag, reason = "placeholder_gold", "placeholder therapy_id: %s" % tid; break
        if flag == "valid":
            pmid = re.search(r"(\d{6,9})", iid); pmid = pmid.group(1) if pmid else ""
            fp = idx.get(pmid)
            if fp:
                d, ev = crc_direction(*title_abstract(fp))
                if d == "non_crc_primary": flag, reason = "non_crc_primary", ev
                elif d == "ambiguous": flag, reason = "ambiguous_check", ev
        if iid in conf and flag == "valid":
            flag, reason = "audit_flagged", "clinician: " + conf[iid]
        elif iid in conf:
            reason = (reason + " | clinician: " + conf[iid])[:160]
        rows.append((iid, flag, reason))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["item_id", "defect_flag", "reason"])
        w.writerows(rows)
    c = collections.Counter(r[1] for r in rows)
    print("CRC defect flags (n=%d):" % len(rows))
    for k, v in c.most_common(): print("  %-18s %d" % (k, v))
    remove = [r for r in rows if r[1] in ("empty_gold", "placeholder_gold", "non_crc_primary", "audit_flagged")]
    amb = [r for r in rows if r[1] == "ambiguous_check"]
    print("\n-> auto-removal candidates (objective defect): %d" % len(remove))
    print("-> ambiguous, need doctor confirm: %d" % len(amb))
    print("-> would remain (valid): %d" % (len(rows) - len(remove) - len(amb)))
    print("saved:", OUT)

if __name__ == "__main__":
    main()
