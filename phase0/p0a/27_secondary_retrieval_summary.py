#!/usr/bin/env python3
"""Secondary retrieval metrics: precision@10 + MRR, paired vs BC3_aa.

Does **not** change the locked hit@10 win rule. Reads per-query TSVs produced
by ``08_retrieval.py`` (with ``precision_at_10`` / ``rr_first_hit`` columns)
and writes a reviewer markdown summary.

Claim tested: neighborhood density (precision) / early rank (MRR) might look
more favorable to MoE than binary hit@10 — we report paired Δ honestly either way.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.paired_stats import bootstrap_delta, sign_test  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _view(r: dict[str, str]) -> str:
    return r.get("feature_view") or r.get("baseline_name", "")


def _score_map(
    rows: list[dict[str, str]],
    *,
    split: str,
    identity: str,
    view: str,
    field: str,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if _view(r) != view:
            continue
        qid = r.get("query_cds_id", "")
        raw = r.get(field, "")
        if not qid or raw == "":
            continue
        try:
            out[qid] = float(raw)
        except ValueError:
            continue
    return out


def _paired_block(
    rows: list[dict[str, str]],
    *,
    focus: str,
    control: str,
    split: str,
    identity: str,
    field: str,
) -> tuple[int, float, float, float, float, float, float] | None:
    a = _score_map(rows, split=split, identity=identity, view=focus, field=field)
    b = _score_map(rows, split=split, identity=identity, view=control, field=field)
    qids = sorted(set(a) & set(b))
    if not qids:
        return None
    aa = [a[q] for q in qids]
    bb = [b[q] for q in qids]
    mean_a = sum(aa) / len(aa)
    mean_b = sum(bb) / len(bb)
    delta, lo, hi = bootstrap_delta(aa, bb)
    _, _, _, p = sign_test(aa, bb)
    return len(qids), mean_a, mean_b, delta, lo, hi, p


def _agg_from_metrics(
    metrics: list[dict[str, str]],
    *,
    view: str,
    split: str,
    identity: str,
    label: str,
    metric: str,
) -> float | None:
    for r in metrics:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field") != label:
            continue
        if r.get("metric_name") != metric:
            continue
        v = r.get("feature_view") or r.get("baseline_name", "")
        if v != view:
            continue
        return float(r["value"])
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-query", type=Path, required=True,
                   help="Per-query TSV from 08_retrieval (must include precision_at_10).")
    p.add_argument("--metrics", type=Path, default=None)
    p.add_argument("--focus-view", default="F7")
    p.add_argument("--control-view", default="BC3_aa")
    p.add_argument("--secondary-view", default="",
                   help="Optional MoE view (e.g. F7_tertile) also compared to control.")
    p.add_argument("--split", default="leave_genus")
    p.add_argument("--identity", default="hard")
    p.add_argument("--label-field", default="broad",
                   help="Used only for metrics aggregate labels; per-query is not filtered.")
    p.add_argument("--shuffle-hit-rate", type=float, default=None,
                   help="Optional shuffled-label hit@10 from 29_shuffle_label_baseline.py.")
    p.add_argument("--title", default="Secondary retrieval metrics (precision@10 + MRR)")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/secondary_retrieval_metrics.md"))
    p.add_argument("--fail-on-empty", action="store_true")
    args = p.parse_args(argv)

    pq = _rows(args.per_query)
    metrics = _rows(args.metrics) if args.metrics else []
    if not pq:
        print(f"ERROR: empty or missing per-query: {args.per_query}", file=sys.stderr)
        return 1

    has_prec = any(r.get("precision_at_10", "") != "" for r in pq)
    has_rr = any(r.get("rr_first_hit", "") != "" for r in pq)
    if not has_prec:
        print(
            "ERROR: per-query lacks precision_at_10 — re-run 08_retrieval.py on this branch.",
            file=sys.stderr,
        )
        return 1

    focus_views = [args.focus_view]
    if args.secondary_view.strip() and args.secondary_view.strip() != args.focus_view:
        focus_views.append(args.secondary_view.strip())

    lines = [
        f"# {args.title}",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        f"**per_query:** `{args.per_query}`",
        f"**setting:** `{args.split}` · `{args.identity}`",
        "",
        "## Scope",
        "",
        "- **Locked primary gate unchanged:** binary hit@10 + paired CI vs BC3_aa.",
        "- **Secondary:** precision@10 (fraction of top-10 same-label) and MRR "
        "(from `rr_first_hit` = 1/rank, 0 if no hit).",
        "- These metrics reward denser / earlier correct neighborhoods; they are "
        "**not** a preregistered win path for Phase 1.",
        "",
    ]

    if metrics:
        lines.extend([
            "## Aggregate snapshot (metrics TSV)",
            "",
            "| view | hit@10 | precision@10 | MRR |",
            "|------|-------:|-------------:|----:|",
        ])
        label = args.label_field
        views_seen = sorted({_view(r) for r in pq if _view(r)})
        for v in views_seen:
            hit = _agg_from_metrics(
                metrics, view=v, split=args.split, identity=args.identity,
                label=label, metric=f"retrieval_at_10_{label}",
            )
            prec = _agg_from_metrics(
                metrics, view=v, split=args.split, identity=args.identity,
                label=label, metric=f"precision_at_10_{label}",
            )
            mrr = _agg_from_metrics(
                metrics, view=v, split=args.split, identity=args.identity,
                label=label, metric=f"mrr_at_10_{label}",
            )
            if hit is None and prec is None and mrr is None:
                continue
            hs = f"{hit:.4f}" if hit is not None else "n/a"
            ps = f"{prec:.4f}" if prec is not None else "n/a"
            ms = f"{mrr:.4f}" if mrr is not None else "n/a"
            lines.append(f"| `{v}` | {hs} | {ps} | {ms} |")
        lines.append("")

    any_paired = False
    for focus in focus_views:
        lines.extend([
            f"## Paired `{focus}` vs `{args.control_view}`",
            "",
            "| metric | n | mean(focus) | mean(control) | Δ | 95% CI | p(sign) |",
            "|--------|--:|------------:|--------------:|--:|--------|--------:|",
        ])
        for metric_name, field in (
            ("precision@10", "precision_at_10"),
            ("MRR", "rr_first_hit"),
            ("hit@10", "hit_at_10"),
        ):
            if metric_name == "MRR" and not has_rr:
                continue
            block = _paired_block(
                pq,
                focus=focus,
                control=args.control_view,
                split=args.split,
                identity=args.identity,
                field=field,
            )
            if block is None:
                lines.append(f"| {metric_name} | — | — | — | — | — | — |")
                continue
            any_paired = True
            n, ma, mb, d, lo, hi, pval = block
            lines.append(
                f"| {metric_name} | {n} | {ma:.4f} | {mb:.4f} | "
                f"{d:.4f} | [{lo:.4f}, {hi:.4f}] | {pval:.4g} |"
            )
        lines.append("")

    if args.shuffle_hit_rate is not None:
        lines.extend([
            "## Shuffled-label context (optional)",
            "",
            f"- Shuffled atlas-label hit@10 ≈ **{args.shuffle_hit_rate:.4f}** "
            f"(from `29_shuffle_label_baseline.py`).",
            "- Compare absolute family/broad rates to this floor; does **not** "
            "rescue MoE vs BC3.",
            "",
        ])

    lines.extend([
        "## Interpretation guardrails",
        "",
        "- If precision/MRR still favor BC3_aa with CI excluding 0: strengthens "
        "the negative (not just binary hit).",
        "- If MoE closes the gap on precision but not hit@10: still not a Phase 1 "
        "win; may inform abstain / purity product framing.",
        "- Do **not** promote secondary metrics to confirmatory without a new prereg.",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output}")
    if args.fail_on_empty and not any_paired:
        print("ERROR: no paired rows", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
