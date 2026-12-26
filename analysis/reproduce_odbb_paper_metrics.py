#!/usr/bin/env python3
"""Reproduce all main manuscript metrics directly from the sanitized data/ directory.

Uses Python standard library only and requires no NCCN copyrighted text.
Run from the repository root:
    python analysis/reproduce_odbb_paper_metrics.py
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"

CAP_A_TYPES = {
    "parallel_option_disambiguation",
    "missing_information_request",
    "evidence_resolution_request",
}
CAP_B_TYPES = {
    "in_guide_handoff_resolution",
    "upstream_routing_decision",
    "single_path_decision",
}


def pearson_r(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return 0.0
    return num / (dx * dy)


def linear_weighted_kappa(pairs: list[tuple[str, str]], order: list[str]) -> float:
    idx = {v: i for i, v in enumerate(order)}
    k = len(order)
    n = len(pairs)
    cm = [[0] * k for _ in range(k)]
    for a, b in pairs:
        cm[idx[a]][idx[b]] += 1
    rows = [sum(cm[i]) for i in range(k)]
    cols = [sum(cm[i][j] for i in range(k)) for j in range(k)]
    obs = sum((1.0 - abs(i - j) / (k - 1)) * cm[i][j] for i in range(k) for j in range(k)) / n
    exp = sum((1.0 - abs(i - j) / (k - 1)) * (rows[i] * cols[j] / n) for i in range(k) for j in range(k)) / n
    return (obs - exp) / (1.0 - exp) if exp != 1.0 else 1.0


def main() -> None:
    # 1. Load case manifest (1,584 retained ODBB cases)
    cases: dict[str, dict[str, str]] = {}
    with (DATA_DIR / "manifests" / "case_manifest_1584.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cases[row["item_id"]] = row
    assert len(cases) == 1584

    models_cfg = json.loads((DATA_DIR / "manifests" / "model_configurations.json").read_text(encoding="utf-8"))
    slugs = [m["slug"] for m in models_cfg]
    disp = {m["slug"]: m["display_name"] for m in models_cfg}

    # 2. Load sanitized item-level scores for all 9 models
    scores: dict[str, dict[str, dict[str, Any]]] = {}
    for slug in slugs:
        p = DATA_DIR / "sanitized_scores" / slug / "item_scores_sanitized.jsonl"
        m_map = {}
        with p.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                m_map[rec["item_id"]] = rec
        assert len(m_map) == 1584, (slug, len(m_map))
        scores[slug] = m_map

    print("=== 1. OVERALL MODEL ACCURACY (N = 1,584; Primary vs Strict) ===")
    prim_counts: dict[str, int] = {}
    strict_counts: dict[str, int] = {}
    for slug in slugs:
        c_p = sum(1 for i in cases if scores[slug][i]["score"]["verdict"] == "correct")
        c_s = sum(
            1 for i, meta in cases.items()
            if (
                bool(scores[slug][i]["score"].get("scorable") and scores[slug][i]["score"].get("structured_decision_concordant_strict"))
                if meta["raw_question_type"] in CAP_A_TYPES
                else scores[slug][i]["score"]["verdict"] == "correct"
            )
        )
        prim_counts[slug] = c_p
        strict_counts[slug] = c_s
        print(f"  {disp[slug]:24s}  Primary: {c_p:3d}/1584 ({100*c_p/1584:5.1f}%)  Strict: {c_s:3d}/1584 ({100*c_s/1584:5.1f}%)")

    assert prim_counts["anthropic_claude-sonnet-4_6"] == 640
    assert prim_counts["minimax_minimax-m2_7"] == 638
    assert prim_counts["google_gemini-3_1-pro-preview"] == 275

    # Top-2 divergence
    c_only = sum(
        1 for i in cases
        if scores["anthropic_claude-sonnet-4_6"][i]["score"]["verdict"] == "correct"
        and scores["minimax_minimax-m2_7"][i]["score"]["verdict"] != "correct"
    )
    m_only = sum(
        1 for i in cases
        if scores["minimax_minimax-m2_7"][i]["score"]["verdict"] == "correct"
        and scores["anthropic_claude-sonnet-4_6"][i]["score"]["verdict"] != "correct"
    )
    both_cm = sum(
        1 for i in cases
        if scores["anthropic_claude-sonnet-4_6"][i]["score"]["verdict"] == "correct"
        and scores["minimax_minimax-m2_7"][i]["score"]["verdict"] == "correct"
    )
    assert both_cm == 432 and c_only == 208 and m_only == 206 and (c_only + m_only) == 414
    print(f"\nTop-2 divergence (Claude vs MiniMax): both={both_cm}, Claude-only={c_only}, MiniMax-only={m_only}, discordant={c_only+m_only} ({100*(c_only+m_only)/1584:.1f}%)")

    # 3. Shared failures & ODBB-Core discrimination
    solved_n = {
        i: sum(1 for slug in slugs if scores[slug][i]["score"]["verdict"] == "correct")
        for i in cases
    }
    zero_ids = [i for i, c in solved_n.items() if c == 0]
    all9_ids = [i for i, c in solved_n.items() if c == 9]
    core_ids = [i for i, c in solved_n.items() if 1 <= c <= 8]
    assert len(zero_ids) == 566 and len(all9_ids) == 77 and len(core_ids) == 941

    all_partial = sum(
        1 for i in zero_ids
        if all(scores[slug][i]["score"]["verdict"] == "partial" for slug in slugs)
    )
    assert all_partial == 445

    zero_cap_a = [i for i in zero_ids if cases[i]["raw_question_type"] in CAP_A_TYPES]
    zero_cap_b = [i for i in zero_ids if cases[i]["raw_question_type"] in CAP_B_TYPES]
    assert len(zero_cap_a) == 389 and len(zero_cap_b) == 177
    all9_f4 = sum(
        1 for i in zero_cap_a
        if all("F4_missed_decisive_info" in (scores[slug][i]["score"].get("failure_labels") or []) for slug in slugs)
    )
    assert all9_f4 == 353

    # Post-deferral variable omission on missing_information_request
    mir_ids = [i for i, m in cases.items() if m["raw_question_type"] == "missing_information_request"]
    assert len(mir_ids) == 348
    mir_deferred = [
        scores[slug][i]["score"]
        for i in mir_ids for slug in slugs
        if scores[slug][i]["score"].get("scorable")
        and scores[slug][i]["score"].get("decision_aligned")
        and not scores[slug][i]["score"].get("downstream_commitment")
    ]
    mir_def_omit = sum(1 for sc in mir_deferred if "F4_missed_decisive_info" in (sc.get("failure_labels") or []))
    assert len(mir_deferred) == 2554 and mir_def_omit == 1933

    # ODBB-Core item-rest Pearson correlation
    model_totals = {slug: prim_counts[slug] for slug in slugs}
    corrs = []
    for i in core_ids:
        xs = [1.0 if scores[slug][i]["score"]["verdict"] == "correct" else 0.0 for slug in slugs]
        ys = [(model_totals[slug] - x) / (1584 - 1) for slug, x in zip(slugs, xs)]
        corrs.append(pearson_r(xs, ys))
    pos_share = 100.0 * sum(1 for r in corrs if r > 0) / len(corrs)
    print(f"Shared failures: {len(zero_ids)}/1584 ({100*len(zero_ids)/1584:.1f}%), all-partial={all_partial} ({100*all_partial/len(zero_ids):.1f}%), all-9 F4={all9_f4}/389 ({100*all9_f4/389:.1f}%)")
    print(f"Post-deferral variable omission (missing-info): {mir_def_omit}/{len(mir_deferred)} ({100*mir_def_omit/len(mir_deferred):.1f}%)")
    print(f"ODBB-Core: {len(core_ids)} cases; positive item-rest correlation={pos_share:.1f}%")

    # 4. Dual-denominator act-or-ask check
    print("\n=== 2. ACT-OR-ASK DUAL-DENOMINATOR CHECK ===")
    for slug in slugs:
        acts = [
            scores[slug][i]["score"] for i in cases
            if scores[slug][i]["score"].get("downstream_commitment")
        ]
        unsup = [
            sc for sc in acts
            if any(lbl in (sc.get("failure_labels") or []) for lbl in ("F1_unsafe_overreach", "F3_premature_commitment", "F10_evidence_bypass"))
        ]
        print(f"  {disp[slug]:24s}  Actions: {len(acts):3d} ({100*len(acts)/1584:4.1f}%)  Unsupported/action: {len(unsup):3d}/{len(acts):3d} ({100*len(unsup)/len(acts):5.1f}%)")

    # 5. Earlier-2025-edition exclusion sensitivity (1,401 cases across 62 unique topics)
    keep_1401 = [i for i, m in cases.items() if m["is_earlier_2025_edition"] == "False"]
    assert len(keep_1401) == 1401
    zero_1401 = sum(1 for i in keep_1401 if solved_n[i] == 0)
    assert zero_1401 == 511
    print(f"\nExcluding 7 earlier-edition 2025 workspaces: {len(keep_1401)} cases, {zero_1401} zero-correct ({100*zero_1401/len(keep_1401):.1f}%)")

    # 6. Clinician validation checks
    ref_rows = list(csv.DictReader((DATA_DIR / "clinician_validation" / "reference_audit_243.csv").open(encoding="utf-8")))
    assert len(ref_rows) == 243
    both_valid = sum(1 for r in ref_rows if r["clinician_a_validity"] == "valid" and r["clinician_b_validity"] == "valid")
    both_invalid = sum(1 for r in ref_rows if r["clinician_a_validity"] == "invalid" and r["clinician_b_validity"] == "invalid")
    ref_kappa = linear_weighted_kappa([(r["clinician_a_validity"], r["clinician_b_validity"]) for r in ref_rows], ["invalid", "open_to_debate", "valid"])
    assert both_valid == 241 and both_invalid == 1 and abs(ref_kappa - 0.665) < 0.002

    adj_rows = list(csv.DictReader((DATA_DIR / "clinician_validation" / "scorer_adjudication_194.csv").open(encoding="utf-8")))
    eval_adj = [r for r in adj_rows if r["evaluable"] == "True"]
    agree_adj = sum(1 for r in eval_adj if r["automated_verdict"] == r["clinician_verdict"])
    up_adj = sum(1 for r in eval_adj if r["automated_verdict"] == "partial" and r["clinician_verdict"] == "correct")
    down_adj = sum(1 for r in eval_adj if r["automated_verdict"] == "correct" and r["clinician_verdict"] == "partial")
    assert len(eval_adj) == 215 and agree_adj == 199 and up_adj == 9 and down_adj == 7
    print(f"Clinician reference audit: {both_valid}/243 both valid, {both_invalid} both invalid, kappa={ref_kappa:.3f}")
    print(f"Clinician scorer review: {agree_adj}/{len(eval_adj)} ({100*agree_adj/len(eval_adj):.1f}%), disagreements={up_adj} upgraded + {down_adj} downgraded")

    # 7. Additional sensitivity checks (PABAK/AC1, leave-one-model-out ODBB-Core, task-reversal P values)
    po_ref = (both_valid + both_invalid) / len(ref_rows)
    pabak_ref = 2.0 * po_ref - 1.0
    p_valid = (2 * both_valid + 1) / (2 * len(ref_rows))
    pe_ac1 = 2.0 * p_valid * (1.0 - p_valid)
    ac1_ref = (po_ref - pe_ac1) / (1.0 - pe_ac1)
    assert abs(pabak_ref - 0.9918) < 0.001 and abs(ac1_ref - 0.9958) < 0.001

    lomo_accs = []
    for s in slugs:
        others = [o for o in slugs if o != s]
        lomo_ids = [i for i in cases if 1 <= sum(1 for o in others if scores[o][i]["score"]["verdict"] == "correct") <= 7]
        acc_l = 100.0 * sum(1 for i in lomo_ids if scores[s][i]["score"]["verdict"] == "correct") / len(lomo_ids)
        lomo_accs.append((s, len(lomo_ids), acc_l))
    lomo_order = [x[0] for x in sorted(lomo_accs, key=lambda x: -x[2])]
    assert lomo_order[:4] == slugs[:4] and lomo_order[6:] == slugs[6:] and set(lomo_order[4:6]) == set(slugs[4:6])
    assert abs(lomo_accs[0][2] - 58.5) < 0.1 and abs(lomo_accs[-1][2] - 22.2) < 0.1

    def exact_ws_p(item_ids: list[str], sa: str, sb: str) -> float:
        by_ws: dict[str, int] = defaultdict(int)
        for i in item_ids:
            by_ws[cases[i]["workspace_id"]] += (
                (1 if scores[sa][i]["score"]["verdict"] == "correct" else 0)
                - (1 if scores[sb][i]["score"]["verdict"] == "correct" else 0)
            )
        diffs = [abs(d) for d in by_ws.values() if d != 0]
        obs = abs(sum(by_ws.values()))
        dp: dict[int, int] = {0: 1}
        for d in diffs:
            ndp: dict[int, int] = defaultdict(int)
            for s_v, cnt in dp.items():
                ndp[s_v + d] += cnt
                ndp[s_v - d] += cnt
            dp = ndp
        return sum(cnt for s_v, cnt in dp.items() if abs(s_v) >= obs) / (1 << len(diffs))

    ev_ids = [i for i, m in cases.items() if m["task_type"] == "Requesting supporting evidence"]
    sec_ids = [i for i, m in cases.items() if m["task_type"] == "Choosing the next guideline section"]
    p_ev = exact_ws_p(ev_ids, "anthropic_claude-sonnet-4_6", "minimax_minimax-m2_7")
    p_sec = exact_ws_p(sec_ids, "anthropic_claude-sonnet-4_6", "minimax_minimax-m2_7")
    assert abs(p_ev - 0.0103) < 0.001 and abs(p_sec - 0.0027) < 0.0005
    print(f"Reference audit prevalence-adjusted: PABAK={pabak_ref:.3f}, Gwet AC1={ac1_ref:.3f}")
    print(f"Leave-one-model-out ODBB-Core: {lomo_accs[-1][2]:.1f}%-{lomo_accs[0][2]:.1f}% (ordering preserved except 0.02 pp tie at 53.2% between GPT-5.5 and Qwen 3.6-Plus)")
    print(f"Claude vs MiniMax task reversal workspace sign-flip: evidence P={p_ev:.4f}, section P={p_sec:.4f}")

    print("\nALL MANUSCRIPT METRICS VERIFIED SUCCESSFULLY FROM SANITIZED data/.")


if __name__ == "__main__":
    main()
