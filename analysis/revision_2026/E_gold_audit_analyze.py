#!/usr/bin/env python3
"""
Full-benchmark gold-audit analysis (R2 #5 / #7 / #1-CRC).
Reads the two oncologists' completed sheets + the sampling manifest, and reports:
inter-rater weighted kappa (full n), gold-error rates with Wilson CIs, and a
per-track breakdown (NCCN vs CRC).

Run from repo root: python3 appeal_revision_2026-07/E_gold_audit_analyze.py
"""
import csv, math, collections, os
from openpyxl import load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "医生审题包_gold_audit")
MANIFEST = os.path.join(ROOT, "appeal_revision_2026-07/E_gold_audit_sample_manifest.csv")
FILES = {"A": "A_审题表_已审核.xlsx", "B": "B_审题表_已审核.xlsx"}
V1 = ["错误", "有争议", "正确"]      # ordinal low->high
V2 = ["找不到", "部分", "找得到"]

def read(fn):
    w = load_workbook(os.path.join(PKG, fn))["审题表"]; d = {}
    for r in range(3, w.max_row + 1):
        try: sid = int(w.cell(r, 1).value)
        except (TypeError, ValueError): continue
        d[sid] = {"c1": (w.cell(r, 6).value or "").strip(),
                  "c2": (w.cell(r, 7).value or "").strip(),
                  "note": str(w.cell(r, 8).value or "").strip()}
    return d

def wkappa(pairs, order):
    idx = {v: i for i, v in enumerate(order)}; k = len(order); n = len(pairs)
    o = collections.Counter(); ra = collections.Counter(); rb = collections.Counter()
    for a, b in pairs:
        o[(idx[a], idx[b])] += 1; ra[idx[a]] += 1; rb[idx[b]] += 1
    w = lambda i, j: 1 - abs(i - j) / (k - 1)
    po = sum(w(i, j) * o[(i, j)] for i in range(k) for j in range(k)) / n
    pe = sum(w(i, j) * ra[i] * rb[j] / n / n for i in range(k) for j in range(k))
    return (po - pe) / (1 - pe) if pe != 1 else 1.0

def wilson(x, n):
    if n == 0: return (0, 0)
    p = x / n; z = 1.96; d = 1 + z * z / n
    c = (p + z * z / 2 / n) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return (max(0, c - h), min(1, c + h))

def main():
    man = {int(r["audit_row"]): r for r in csv.DictReader(open(MANIFEST, encoding="utf-8"))}
    A, B = read(FILES["A"]), read(FILES["B"])
    ids = list(man)
    print("rated: A=%d B=%d / %d" % (len(A), len(B), len(man)))

    p1 = [(A[s]["c1"], B[s]["c1"]) for s in ids if A[s]["c1"] in V1 and B[s]["c1"] in V1]
    p2 = [(A[s]["c2"], B[s]["c2"]) for s in ids if A[s]["c2"] in V2 and B[s]["c2"] in V2]
    print("① clinical-correctness weighted kappa = %.3f (agreement %.1f%%, n=%d)"
          % (wkappa(p1, V1), 100 * sum(a == b for a, b in p1) / len(p1), len(p1)))
    print("② traceability        weighted kappa = %.3f (agreement %.1f%%, n=%d)"
          % (wkappa(p2, V2), 100 * sum(a == b for a, b in p2) / len(p2), len(p2)))

    def rate(pred, track=None):
        ks = [s for s in ids if track is None or man[s]["track"] == track]
        x = sum(1 for s in ks if pred(A[s], B[s])); lo, hi = wilson(x, len(ks))
        return x, len(ks), 100 * x / len(ks), 100 * lo, 100 * hi

    print("\nGold quality (overall):")
    for lab, f in [("both wrong", lambda a, b: a["c1"] == "错误" and b["c1"] == "错误"),
                   ("either wrong", lambda a, b: a["c1"] == "错误" or b["c1"] == "错误"),
                   ("both correct", lambda a, b: a["c1"] == "正确" and b["c1"] == "正确")]:
        x, n, p, lo, hi = rate(f); print("  %-13s %3d/%d = %.1f%% [%.1f, %.1f]" % (lab, x, n, p, lo, hi))

    print("\nBy track (either-wrong):")
    for tr in ["NCCN", "CRC"]:
        x, n, p, lo, hi = rate(lambda a, b: a["c1"] == "错误" or b["c1"] == "错误", tr)
        print("  %-5s %3d/%d = %.1f%% [%.1f, %.1f]" % (tr, x, n, p, lo, hi))

    flag = [s for s in ids if A[s]["c1"] == "错误" or B[s]["c1"] == "错误"]
    print("\nFlagged (either wrong): %d  (NCCN %d, CRC %d)"
          % (len(flag), sum(man[s]["track"] == "NCCN" for s in flag),
             sum(man[s]["track"] == "CRC" for s in flag)))

if __name__ == "__main__":
    main()
