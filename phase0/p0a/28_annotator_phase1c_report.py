#!/usr/bin/env python3
"""Phase 1C annotator report: precision @ coverage vs preregistered targets.

Reads ``query_moe_v2_*.tsv`` from ``12_annotate_queries.py`` and evaluates
selective prediction on the query split:

  L2 broad: precision ≥ 0.85 at coverage ≥ 20%
  L3 family: precision ≥ 0.90 at coverage 5–10% (report attained coverage band)

Also sweeps purity / confidence thresholds so a miss is visible as science,
not as a missing plot. Optional BC3_aa annotation TSV for the same curves.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _f(r: dict[str, str], key: str, default: float = float("nan")) -> float:
    raw = r.get(key, "")
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _eligible_broad(r: dict[str, str]) -> bool:
    t = r.get("true_broad_label", "")
    return bool(t) and t not in NON_EVAL_LABELS


def _eligible_family(r: dict[str, str]) -> bool:
    return bool(r.get("true_family_label", ""))


def fixed_threshold_from_file(rows: list[dict[str, str]], level: str) -> tuple[float, float, int, int]:
    """Use deployed abstain flags (product operating point)."""
    if level == "broad":
        elig = [r for r in rows if _eligible_broad(r)]
        true_k, pred_k = "true_broad_label", "predicted_broad_label"
    else:
        elig = [r for r in rows if _eligible_family(r)]
        true_k, pred_k = "true_family_label", "predicted_family_label"
    if not elig:
        return float("nan"), float("nan"), 0, 0
    called = [r for r in elig if r.get("abstain") != "True" and r.get(pred_k)]
    cov = len(called) / len(elig)
    if not called:
        return float("nan"), 0.0, 0, 0
    n_ok = sum(1 for r in called if r[pred_k] == r.get(true_k))
    return n_ok / len(called), cov, len(called), n_ok


def _l3_diagnostics(rows: list[dict[str, str]]) -> list[str]:
    """Explain L3 n_called=0 (empty GFF labels vs abstain vs reporting)."""
    elig = [r for r in rows if _eligible_family(r)]
    n_elig = len(elig)
    n_true = sum(1 for r in rows if r.get("true_family_label"))
    n_vote = sum(1 for r in rows if r.get("vote_family_label"))
    n_pred = sum(1 for r in rows if r.get("predicted_family_label"))
    n_nonabs = sum(1 for r in rows if r.get("abstain") != "True")
    n_nonabs_elig = sum(1 for r in elig if r.get("abstain") != "True")
    n_nonabs_vote = sum(
        1 for r in elig
        if r.get("abstain") != "True" and r.get("vote_family_label")
    )
    lines = [
        "#### L3 family diagnostics",
        "",
        f"- rows with `true_family_label`: {n_true}/{len(rows)}",
        f"- eligible (true family present): {n_elig}",
        f"- rows with `vote_family_label`: {n_vote}/{len(rows)}",
        f"- rows with `predicted_family_label` (non-cleared): {n_pred}/{len(rows)}",
        f"- non-abstain rows: {n_nonabs}; non-abstain ∩ eligible: {n_nonabs_elig}",
        f"- non-abstain ∩ eligible ∩ nonempty vote: {n_nonabs_vote}",
        "",
    ]
    if n_true == 0:
        lines.append(
            "- **Diagnosis:** no true family labels on queries — likely annotated "
            "with empty GFF `family_labels.tsv`. Re-run v2 with "
            "`--family-labels phase0/labels/family_labels_hmmer.tsv`."
        )
        lines.append("- **Status:** L3 **not successfully evaluated** (not a fair Fail).")
    elif n_vote == 0:
        lines.append(
            "- **Diagnosis:** votes empty — atlas neighbors lack family labels "
            "(same GFF vs HMMER issue)."
        )
        lines.append("- **Status:** L3 **not successfully evaluated**.")
    elif n_nonabs_vote == 0 and n_nonabs_elig > 0:
        lines.append(
            "- **Diagnosis:** non-abstain eligible rows exist but votes empty / preds cleared."
        )
        lines.append("- **Status:** L3 **not successfully evaluated**.")
    elif n_pred == 0 and n_nonabs == 0:
        lines.append("- **Diagnosis:** all queries abstained at deployed threshold.")
        lines.append("- **Status:** L3 operating point has zero coverage (fair zero).")
    else:
        lines.append("- **Diagnosis:** see deployed table / sweep above.")
    lines.append("")
    return lines


def best_coverage_at_precision(
    rows: list[dict[str, str]],
    *,
    score_key: str,
    true_key: str,
    vote_key: str,
    eligible,
    target_prec: float,
) -> tuple[float, float, float]:
    """Max coverage among thresholds meeting target precision; return (thr, prec, cov)."""
    elig = [r for r in rows if eligible(r)]
    if not elig:
        return float("nan"), float("nan"), 0.0
    scores = sorted({
        _f(r, score_key) for r in elig if math.isfinite(_f(r, score_key))
    })
    best = (float("nan"), float("nan"), 0.0)
    for thr in scores:
        called = [r for r in elig if _f(r, score_key) >= thr]
        if not called:
            continue
        preds_ok = 0
        n_eval = 0
        for r in called:
            pred = r.get(vote_key) or r.get(
                "predicted_broad_label" if "broad" in true_key else "predicted_family_label",
                "",
            )
            if not pred:
                continue
            n_eval += 1
            if pred == r.get(true_key):
                preds_ok += 1
        if n_eval == 0:
            continue
        prec = preds_ok / n_eval
        cov = len(called) / len(elig)
        if prec + 1e-12 >= target_prec and cov >= best[2]:
            best = (thr, prec, cov)
    return best


def analyze_file(path: Path, name: str) -> list[str]:
    rows = _rows(path)
    lines = [
        f"### `{name}` — `{path.name}`",
        "",
        f"- n_rows: {len(rows)}",
    ]
    n_abs = sum(1 for r in rows if r.get("abstain") == "True")
    lines.append(
        f"- abstain (deployed flags): {n_abs}/{len(rows)} ({n_abs / len(rows):.3f})"
        if rows else "- abstain: n/a"
    )
    lines.append("")

    bp, bc, bn, bok = fixed_threshold_from_file(rows, "broad")
    fp, fc, fn, fok = fixed_threshold_from_file(rows, "family")
    lines.extend([
        "#### Deployed abstain operating point",
        "",
        "| level | precision | coverage | n_called | n_correct | Phase 1C target | pass? |",
        "|-------|----------:|---------:|---------:|----------:|-----------------|------:|",
    ])
    l2_pass = math.isfinite(bp) and bp >= 0.85 and bc >= 0.20
    lines.append(
        f"| L2 broad | {bp:.4f} | {bc:.4f} | {bn} | {bok} | "
        f"prec≥0.85 @ cov≥0.20 | {'YES' if l2_pass else 'NO'} |"
    )
    l3_pass = math.isfinite(fp) and fp >= 0.90 and 0.05 <= fc <= 0.10
    lines.append(
        f"| L3 family | {fp:.4f} | {fc:.4f} | {fn} | {fok} | "
        f"prec≥0.90 @ cov∈[0.05,0.10] | {'YES' if l3_pass else 'NO'} |"
    )
    lines.append("")
    lines.extend(_l3_diagnostics(rows))

    score_key = "confidence_score"
    if not any(math.isfinite(_f(r, "confidence_score")) for r in rows):
        score_key = "topk_broad_purity" if any(r.get("topk_broad_purity") for r in rows) else "vote_fraction"

    thr_b, prec_b, cov_b = best_coverage_at_precision(
        rows,
        score_key=score_key,
        true_key="true_broad_label",
        vote_key="vote_broad_label",
        eligible=_eligible_broad,
        target_prec=0.85,
    )
    thr_f, prec_f, cov_f = best_coverage_at_precision(
        rows,
        score_key="topk_family_purity" if any(r.get("topk_family_purity") for r in rows) else score_key,
        true_key="true_family_label",
        vote_key="vote_family_label",
        eligible=_eligible_family,
        target_prec=0.90,
    )
    lines.extend([
        f"#### Threshold sweep (score keys; uses vote_* labels so abstain clears do not block)",
        "",
        f"| level | target_prec | best_cov | thr | prec_at_thr | score_key |",
        f"|-------|------------:|---------:|----:|------------:|-----------|",
        f"| L2 broad | 0.85 | {cov_b:.4f} | {thr_b:.4f} | {prec_b:.4f} | `{score_key}` |",
        f"| L3 family | 0.90 | {cov_f:.4f} | {thr_f:.4f} | {prec_f:.4f} | `topk_family_purity` |",
        "",
        "- Sweep pass (L2): cov≥0.20 at prec≥0.85 — "
        f"{'YES' if cov_b >= 0.20 and math.isfinite(prec_b) and prec_b >= 0.85 else 'NO'}",
        "- Sweep pass (L3 in band): "
        f"{'YES' if 0.05 <= cov_f <= 0.10 and math.isfinite(prec_f) and prec_f >= 0.90 else 'NO'} "
        f"(cov={cov_f:.4f})",
        "",
    ])
    return lines

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--annotations", type=Path, action="append", default=[],
                   help="Annotation TSV (repeatable). Default: query_moe_v2_F7.tsv")
    p.add_argument("--annotations-dir", type=Path, default=Path("phase0/annotations"))
    p.add_argument("--calibration-json", type=Path,
                   default=Path("phase0/calibration/calibration.json"),
                   help="From 13_calibrate_annotator.py (default path).")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/annotator_phase1c_report.md"))
    args = p.parse_args(argv)

    paths = list(args.annotations)
    if not paths:
        default = args.annotations_dir / "query_moe_v2_F7.tsv"
        if default.is_file():
            paths.append(default)
        # pick up BC3 if present
        for cand in sorted(args.annotations_dir.glob("query_*v2*.tsv")):
            if cand not in paths:
                paths.append(cand)

    lines = [
        "# Phase 1C annotator — precision @ coverage",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        "## Preregistered targets (`phase1_preregistration.md`)",
        "",
        "| Level | Precision | Coverage |",
        "|-------|----------:|---------:|",
        "| L2 broad | ≥ 0.85 | ≥ 0.20 |",
        "| L3 family | ≥ 0.90 | 0.05–0.10 |",
        "",
        "Product confidence is MoE-only (no BC3_aa in the score).",
        "",
    ]

    if args.calibration_json.is_file():
        lines.extend([
            "## Calibration artifact",
            "",
            f"- `{args.calibration_json}` present",
            "",
        ])
        try:
            import json
            cal = json.loads(args.calibration_json.read_text())
            fit = cal.get("fit_status") or cal.get("level_2_broad", {}).get("fit_status", "")
            if fit and fit != "ok":
                lines.append(
                    f"**fit_status=`{fit}` — not a successful calibrated OP; "
                    "prefer threshold-sweep / deployed numbers below.**"
                )
                lines.append("")
            lines.append("```")
            lines.append(json.dumps(cal, indent=2)[:2000])
            lines.append("```")
            lines.append("")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"- could not parse calibration JSON: {exc}")
            lines.append("")

    if not paths:
        lines.extend([
            "## Status",
            "",
            f"_No annotation TSVs found under `{args.annotations_dir}`. "
            "Run `sbatch submit/p0a/run_annotate_moe_v2.sh` on LRC, then re-run this script._",
            "",
            "**Phase 1C scientific status: NOT EVALUATED (missing artifacts).**",
            "",
        ])
    else:
        lines.append("## Results")
        lines.append("")
        any_l2 = False
        for path in paths:
            if not path.is_file():
                lines.append(f"- missing `{path}`")
                continue
            chunk = analyze_file(path, path.stem)
            lines.extend(chunk)
            # crude pass detect
            text = "\n".join(chunk)
            if "| L2 broad |" in text and "| YES |" in text:
                any_l2 = True
        lines.extend([
            "## Verdict",
            "",
            "- This closes the ‘Produced’ gap for annotator v2: report pass/fail "
            "against Phase 1C numbers even when negative.",
            "- A fail on precision@coverage does **not** reopen MoE vs BC3 retrieval; "
            "it clarifies whether selective prediction rescues a usable operating point.",
            "",
        ])
        if not any_l2:
            lines.append(
                "**Likely outcome on this panel (based on retrieval negatives):** "
                "L2/L3 targets hard to hit with MoE-only confidence; confirm with the table above."
            )
            lines.append("")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
