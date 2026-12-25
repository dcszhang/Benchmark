#!/usr/bin/env python3
"""
HISTORICAL REVIEW SNAPSHOT — not the final source-linked implementation.

This file predates the corrected CRC source-key audit and must not be used for
final manuscript numbers. It will be replaced in the publication release.

ODBB contamination / recency robustness analysis (Supplementary S8).
Reproducible: reads the authoritative 9-model scoring run (scores_v6) plus the
CRC publication years indexed in the manuscript's Supplementary S4. Produces
(a) the cross-model recency correlation on the NCCN headline metric, and
(b) the date-stratified CRC analysis.

Paths below assume the authors' scoring layout; adjust ODBB_ROOT to your local
copy of the released per-item scores and gold.
"""
import json, re, os, math, collections

ROOT = os.environ.get("ODBB_ROOT", ".")
SCORES = os.path.join(ROOT, "scores_v6")
SUPP_TEX = os.path.join(ROOT, "supplementary.tex")

MODELS = {
    "anthropic_claude-sonnet-4_6":     ("Claude Sonnet 4.6",       14),
    "openai_gpt-5_5":                  ("GPT-5.5",                 16),
    "google_gemini-2_5-pro":           ("Gemini 2.5 Pro",          6),
    "google_gemini-3_1-pro-preview":   ("Gemini 3.1 Pro Preview",  14),
    "qwen_qwen3_6-plus":               ("Qwen 3.6-Plus",           16),
    "deepseek_deepseek-v4-pro":        ("DeepSeek V4 Pro",         16),
    "z-ai_glm-5":                      ("GLM-5",                   14),
    "z-ai_glm-5_1":                    ("GLM-5.1",                 16),
    "minimax_minimax-m2_7":            ("Minimax M2.7",            15),
}


def spearman(x, y):
    n = len(x)
    def rank(v):
        s = sorted(range(n), key=lambda i: v[i]); r = [0.0] * n; i = 0
        while i < n:
            j = i
            while j + 1 < n and v[s[j + 1]] == v[s[i]]: j += 1
            a = sum(range(i, j + 1)) / (j - i + 1)
            for k in range(i, j + 1): r[s[k]] = a
            i = j + 1
        return r
    rx, ry = rank(x), rank(y); mx = sum(rx) / n; my = sum(ry) / n
    num = sum((rx[i] - mx) * (ry[i] - my) for i in range(n))
    den = (sum((rx[i]-mx)**2 for i in range(n)) * sum((ry[i]-my)**2 for i in range(n))) ** .5
    return num / den if den else 0.0


def pval(rho, n):
    if abs(rho) >= 1 or n < 3: return float("nan")
    t = rho * math.sqrt((n - 2) / (1 - rho * rho))
    return 2 * (1 - 0.5 * (1 + math.erf(abs(t) / math.sqrt(2))))


def load_pmid_years():
    """PMID -> publication year from the manuscript Supplementary S4 table."""
    txt = open(SUPP_TEX, encoding="utf-8").read()
    i = txt.find("Supplementary S4"); j = txt.find("\\section*", i + 10)
    seg = txt[i: j if j > 0 else len(txt)]
    rows = re.findall(r"(?m)^\s*(\d{6,9})\s*&.*?&\s*(\d{4})\s*\\\\", seg)
    return {p: int(y) for p, y in rows}


def main():
    years = load_pmid_years()
    rows = []
    item_correct = collections.defaultdict(lambda: [0, 0])
    item_cp = collections.defaultdict(lambda: [0, 0])
    for d, (name, mon) in MODELS.items():
        nt = strict = 0
        for line in open(os.path.join(SCORES, d, "item_scores.jsonl"), encoding="utf-8"):
            r = json.loads(line); sc = r.get("score") or {}
            if r.get("surface") == "nccn_structured":
                nt += 1
                if isinstance(sc, dict) and sc.get("structured_decision_concordant_strict") is True:
                    strict += 1
            elif r.get("surface") == "crc_case":
                m = re.search(r"(\d{6,9})", r.get("item_id", ""))
                if not m or m.group(1) not in years: continue
                p = m.group(1); v = sc.get("verdict") if isinstance(sc, dict) else None
                item_correct[p][0] += 1 if v == "correct" else 0; item_correct[p][1] += 1
                item_cp[p][0] += 1 if v in ("correct", "partial") else 0; item_cp[p][1] += 1
        rows.append((name, mon, strict / nt))

    print("(A) CROSS-MODEL RECENCY (NCCN strict-concordance headline metric)")
    for name, mon, acc in sorted(rows, key=lambda r: -r[2]):
        print("  %-24s month=%-3d %.3f" % (name, mon, acc))
    mons = [r[1] for r in rows]; accs = [r[2] for r in rows]; rho = spearman(mons, accs)
    print("  Spearman(release_month, NCCN accuracy) = %.3f (p=%.2f, n=9)\n" % (rho, pval(rho, 9)))

    def binof(y): return "<=2022" if y <= 2022 else ("2023-2024" if y <= 2024 else "2025-2026")
    pooled = collections.defaultdict(lambda: [0, 0, 0]); ys, mc, mcp = [], [], []
    for p in item_correct:
        b = binof(years[p])
        pooled[b][0] += item_correct[p][0]; pooled[b][1] += item_cp[p][0]; pooled[b][2] += item_correct[p][1]
        ys.append(years[p]); mc.append(item_correct[p][0] / item_correct[p][1]); mcp.append(item_cp[p][0] / item_cp[p][1])
    print("(B) DATE-STRATIFIED CRC (%d/419 items with recovered years)" % len(ys))
    for b in ["<=2022", "2023-2024", "2025-2026"]:
        c, cp, n = pooled[b]
        print("  %-12s correct %.1f%%  correct|partial %.1f%%  (n=%d)" % (b, 100*c/n, 100*cp/n, n))
    n = len(ys); r1 = spearman(ys, mc); r2 = spearman(ys, mcp)
    print("  item-level Spearman(year, correct)=%.3f (p=%.2f); (year, correct|partial)=%.3f (p=%.2f)"
          % (r1, pval(r1, n), r2, pval(r2, n)))
    print("  Contamination-by-memorization predicts negative rho; observed ~0 => no age effect.")


if __name__ == "__main__":
    main()
