#!/usr/bin/env python3
"""Phase 0 milestone sign-off from recorded metrics and diagnostics.

Reads aggregate metrics + reviewer diagnostics and writes a single sign-off
markdown with hypothesis, endpoints, outcomes, product decision, and which
external review items were accepted vs deferred.

Fusion claims require paired bootstrap CI (lower > 0, p < 0.05), not aggregate-only.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.paired_stats import (  # noqa: E402
    fusion_verdict,
    paired_comparison,
    parse_paired_row_from_md,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _metric(
    rows: list[dict[str, str]],
    *,
    split: str,
    identity: str,
    view: str,
    label: str = "broad",
) -> float | None:
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field") != label:
            continue
        if r.get("metric_name") != f"retrieval_at_10_{label}":
            continue
        v = r.get("feature_view") or r.get("baseline_name", "")
        if v != view:
            continue
        try:
            return float(r["value"])
        except (KeyError, ValueError):
            continue
    return None


def _hybrid_metric(
    rows: list[dict[str, str]],
    *,
    split: str,
    identity: str,
    fuse: str,
) -> float | None:
    label = "broad"
    tag = f"HYBRID_{fuse.replace(',', '_')}"
    for r in rows:
        if r.get("method") != "hybrid":
            continue
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field") != label:
            continue
        if r.get("metric_name") != f"retrieval_at_10_{label}":
            continue
        v = r.get("feature_view", "")
        if v != tag and r.get("baseline_name", "") != fuse:
            continue
        try:
            return float(r["value"])
        except (KeyError, ValueError):
            continue
    return None


def _hybrid_paired_from_md(
    text: str,
    *,
    split: str = "leave_genus",
    identity: str = "hard",
) -> tuple[float, float, float, float] | None:
    return parse_paired_row_from_md(text, split=split, identity=identity)


def _hybrid_paired_from_per_query(
    hybrid_pq: list[dict[str, str]],
    control_pq: list[dict[str, str]],
    *,
    split: str = "leave_genus",
    identity: str = "hard",
) -> tuple[float, float, float, float] | None:
    return paired_comparison(
        hybrid_pq,
        control_pq,
        focus_view="HYBRID_F7_BC3_aa",
        control_view="BC3_aa",
        split=split,
        identity=identity,
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hard-metrics", type=Path,
                   default=Path("phase0/retrieval/moe_hard_identity_metrics.tsv"))
    p.add_argument("--f9-hard-metrics", type=Path,
                   default=Path("phase0/retrieval/f9_hard_identity_metrics.tsv"))
    p.add_argument("--hybrid-metrics", type=Path,
                   default=Path("phase0/retrieval/hybrid_sweeps_metrics.tsv"))
    p.add_argument("--hybrid-diag", type=Path,
                   default=Path("phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md"))
    p.add_argument("--hybrid-per-query", type=Path,
                   default=Path("phase0/retrieval/hybrid_sweeps_per_query.tsv"))
    p.add_argument("--control-per-query", type=Path,
                   default=Path("phase0/retrieval/moe_hard_identity_per_query.tsv"))
    p.add_argument("--f1f7-diag", type=Path,
                   default=Path("phase0/reports/f1f7_reviewer_diagnostics.md"))
    p.add_argument("--f9-diag", type=Path,
                   default=Path("phase0/reports/f9_hard_reviewer_diagnostics.md"))
    p.add_argument("--stratified-md", type=Path,
                   default=Path("phase0/reports/stratified_broad_retrieval.md"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/phase0_milestone_signoff.md"))
    args = p.parse_args(argv)

    hard = _rows(args.hard_metrics)
    f9_hard = _rows(args.f9_hard_metrics)
    hybrid = _rows(args.hybrid_metrics)
    hybrid_pq = _rows(args.hybrid_per_query)
    control_pq = _rows(args.control_per_query)

    f7_lg = _metric(hard, split="leave_genus", identity="hard", view="F7")
    bc3_lg = _metric(hard, split="leave_genus", identity="hard", view="BC3_aa")
    f9_lg = _metric(f9_hard, split="leave_genus", identity="hard", view="F9")
    f7_for_f9 = _metric(f9_hard, split="leave_genus", identity="hard", view="F7")
    if f7_for_f9 is None:
        f7_for_f9 = f7_lg
    hyb_lg = _hybrid_metric(hybrid, split="leave_genus", identity="hard", fuse="F7,BC3_aa")

    paired = None
    if hybrid_pq and control_pq:
        paired = _hybrid_paired_from_per_query(
            hybrid_pq, control_pq, split="leave_genus", identity="hard",
        )
    if paired is None and args.hybrid_diag.is_file():
        paired = _hybrid_paired_from_md(args.hybrid_diag.read_text())

    hybrid_aggregate_positive = (
        hyb_lg is not None and bc3_lg is not None and hyb_lg > bc3_lg
    )
    ci_lo = ci_hi = p_sign = delta_paired = None
    if paired is not None:
        delta_paired, ci_lo, ci_hi, p_sign = paired
    fusion_state = fusion_verdict(
        aggregate_positive=hybrid_aggregate_positive,
        ci_lo=ci_lo,
        p_sign=p_sign,
    )

    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""

    routing_negative = (
        f7_lg is not None and bc3_lg is not None and f7_lg < bc3_lg
    )
    f9_negative = f9_lg is not None and f7_for_f9 is not None and f9_lg < f7_for_f9

    lines = [
        "# Phase 0 Milestone Sign-off",
        "",
        f"**Generated:** {now}  ",
        f"**code_commit:** `{commit}`",
        "",
        "## Hypothesis tested",
        "Whole-CDS MoE routing features (F7) and window-level routing (F9) improve",
        "cross-genus broad functional retrieval vs amino-acid composition (BC3_aa)",
        "under hard paralog masking (`leave_genus` split).",
        "",
        "## Primary endpoint",
        "- `leave_genus` | `broad` | `hard` / `very_hard` | retrieval@10",
        "- Paired query-level bootstrap CI and sign test vs BC3_aa",
        "",
        "## Recorded outcomes",
        "",
        "| Comparison | leave_genus hard broad@10 | Verdict |",
        "|------------|--------------------------:|---------|",
    ]
    if f7_lg is not None and bc3_lg is not None:
        lines.append(
            f"| F7 vs BC3_aa | F7={f7_lg:.4f}, BC3_aa={bc3_lg:.4f} "
            f"(Δ={(f7_lg - bc3_lg) * 100:.1f} pp) | "
            f"{'**negative**' if f7_lg < bc3_lg else 'review'} |",
        )
    else:
        lines.append("| F7 vs BC3_aa | (metrics missing) | **incomplete** |")

    if f9_lg is not None and f7_for_f9 is not None:
        lines.append(
            f"| F9 vs F7 | F9={f9_lg:.4f}, F7={f7_for_f9:.4f} "
            f"(Δ={(f9_lg - f7_for_f9) * 100:.1f} pp) | "
            f"{'**negative**' if f9_lg < f7_for_f9 else 'review'} |",
        )
    elif f9_hard:
        lines.append("| F9 vs F7 | F9 metrics present | see f9 diagnostics |")
    else:
        lines.append("| F9 vs F7 | not run / missing | **pending or N/A** |")

    if hyb_lg is not None and bc3_lg is not None:
        agg_delta_pp = (hyb_lg - bc3_lg) * 100
        if fusion_state == "fusion_supported":
            hybrid_verdict = "**supports fusion (paired CI)**"
        elif fusion_state == "fusion_inconclusive":
            hybrid_verdict = "**inconclusive (paired CI includes zero)**"
        else:
            hybrid_verdict = "**negative**"
        paired_note = ""
        if delta_paired is not None and ci_lo is not None and p_sign is not None:
            paired_note = (
                f"; paired Δ={delta_paired * 100:.2f} pp, "
                f"95% CI [{ci_lo * 100:.2f}, {ci_hi * 100:.2f}] pp, p={p_sign:.3g}"
            )
        lines.append(
            f"| F7+BC3_aa hybrid vs BC3_aa | hybrid={hyb_lg:.4f}, BC3_aa={bc3_lg:.4f} "
            f"(aggregate Δ={agg_delta_pp:.2f} pp{paired_note}) | {hybrid_verdict} |",
        )
    else:
        lines.append("| F7+BC3_aa hybrid vs BC3_aa | (hybrid metrics missing) | **run closeout** |")

    lines.extend([
        "",
        f"**Fusion state:** `{fusion_state}` "
        "(requires paired CI lower > 0 and p < 0.05 for `fusion_supported`).",
        "",
        "## Product decision (pre-registered rubric)",
        "",
    ])
    if fusion_state == "fusion_supported":
        lines.append(
            "- **Fusion path:** F7+BC3_aa beats BC3_aa on primary endpoint with paired support →",
            " prototype hybrid annotator; document fusion story.",
        )
    elif routing_negative and (f9_negative or f9_lg is None):
        lines.append(
            "- **Pooled routing negative:** Do not claim MoE beats composition.",
            "- **Hybrid fusion:** "
            + (
                "aggregate gain but **not statistically supported** — do not ship hybrid as validated."
                if fusion_state == "fusion_inconclusive"
                else "does not beat BC3_aa on aggregate."
            ),
            "- **Ship options:** (1) F7 pipeline as **method demo** with documented limitations;",
            " (2) BC3_aa-forward annotator for accuracy (eval control, not MoE product);",
            " (3) Phase 1: pooling ablations + family labels before scaling genomes.",
        )
    else:
        lines.append("- **Incomplete:** Re-run `submit/p0a/run_phase0_closeout.sh` on LRC.")

    lines.extend([
        "",
        "## External review triage (2026-07-09)",
        "",
        "### Accepted and implemented",
        "- Automate post-eval diagnostics (no full re-eval) in overnight/closeout chain.",
        "- Remove silent diagnostic failure (`|| true`).",
        "- F7 vs F2 paired diagnostics (`--secondary-view`).",
        "- Stratified broad-label analysis with explicit filter audit.",
        "- Hybrid eval with per-query output for paired fusion tests.",
        "- Milestone sign-off uses paired hybrid CI (not aggregate-only).",
        "",
        "### Accepted — manual / operational",
        "- Update `team_status_report.md` and regenerate HTML/PPTX on LRC.",
        "- Archive gold bundle (`backup_p0a_bundle.sh`).",
        "- Sync small reports to Dori for git review (not large `.npy`).",
        "",
        "### Deferred — Phase 1",
        "- Snakemake/Nextflow DAG — bash+SLURM sufficient for Phase 0.",
        "- BC3_aa annotator v2 with abstain — Phase 1 MoE annotator v2.",
        "- Scale to more genomes — only after pre-registered MoE signal.",
        "",
        "## Linked artifacts",
        f"- F1–F7 diagnostics: `{args.f1f7_diag}`",
        f"- F9 hard diagnostics: `{args.f9_diag}`",
        f"- Hybrid diagnostics: `{args.hybrid_diag}`",
        f"- Stratified report: `{args.stratified_md}`",
        f"- Hard metrics: `{args.hard_metrics}`",
        f"- Hybrid metrics: `{args.hybrid_metrics}`",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output} (fusion_state={fusion_state})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
