#!/usr/bin/env python3
"""Aggregate retrieval sweep metrics into a presentation-ready markdown report."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import utc_now  # noqa: E402


def load_tsv(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def view_name(row: dict[str, str]) -> str:
    if row.get("method") == "moe":
        return row.get("feature_view") or "F2"
    return row.get("baseline_name") or row.get("feature_view") or "?"


VIEW_ORDER = ("F1", "F2", "BC2_codon", "BC3_aa", "BC4_tetra")


def sort_views(names: set[str]) -> list[str]:
    def key(v: str) -> tuple[int, str]:
        try:
            return (VIEW_ORDER.index(v), v)
        except ValueError:
            return (99, v)
    return sorted(names, key=key)


def pivot(
    rows: list[dict[str, str]],
    *,
    split_policy: str,
    label_field: str,
    identity: str,
    metric_prefix: str = "retrieval_at_",
) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split_policy:
            continue
        if r.get("label_field") != label_field:
            continue
        if r.get("identity_setting") != identity:
            continue
        mn = r.get("metric_name", "")
        if not mn.startswith(metric_prefix):
            continue
        out[view_name(r)] = float(r["value"])
    return out


def best_view(vals: dict[str, float]) -> tuple[str, float]:
    if not vals:
        return "?", float("nan")
    name = max(vals, key=vals.get)
    return name, vals[name]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics_sweep.tsv"))
    p.add_argument("--provenance", type=Path,
                   default=Path("phase0/labels/broad_label_rules.provenance.json"))
    p.add_argument("--per-category", type=Path,
                   default=Path("phase0/retrieval/broad_per_category.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/presentation_summary.md"))
    args = p.parse_args(argv)

    if not args.metrics.exists():
        print(f"ERROR: missing {args.metrics}", file=sys.stderr)
        return 1

    rows = load_tsv(args.metrics)
    views = sort_views({view_name(r) for r in rows})

    label_stats = {}
    if args.provenance.exists():
        label_stats = json.loads(args.provenance.read_text())

    lines = [
        "# Phase 0 retrieval — presentation summary",
        "",
        f"Generated: {utc_now()}",
        "",
        "## Corpus & labels",
        "",
    ]

    if label_stats:
        counts = label_stats.get("counts_by_category", {})
        n_cds = label_stats.get("n_cds", "?")
        n_elig = label_stats.get("n_evaluation_eligible", "?")
        lines.append(f"- CDS total: **{n_cds}**")
        if isinstance(n_cds, int) and isinstance(n_elig, int) and n_cds:
            pct = 100.0 * n_elig / n_cds
            lines.append(f"- Broad-label evaluable: **{n_elig}** ({pct:.1f}%)")
        else:
            lines.append(f"- Broad-label evaluable: **{n_elig}** / {n_cds}")
        lines.append("- Top broad categories:")
        for cat, n in sorted(counts.items(), key=lambda x: -x[1])[:6]:
            lines.append(f"  - `{cat}`: {n}")
    else:
        lines.append("_No broad_label provenance found._")

    lines.extend([
        "",
        "## Main result — same-label retrieval@10 (medium identity)",
        "",
        "### Random split (`split_random`)",
        "",
        "| View | Genus@10 | Broad@10 |",
        "|------|---------:|---------:|",
    ])

    genus_rand = pivot(rows, split_policy="random", label_field="genus", identity="medium")
    broad_rand = pivot(rows, split_policy="random", label_field="broad", identity="medium")
    for v in views:
        g = genus_rand.get(v, float("nan"))
        b = broad_rand.get(v, float("nan"))
        lines.append(f"| {v} | {g:.4f} | {b:.4f} |")

    g_best, g_val = best_view(genus_rand)
    b_best, b_val = best_view(broad_rand)
    f2_g = genus_rand.get("F2", float("nan"))
    f2_b = broad_rand.get("F2", float("nan"))

    lines.extend([
        "",
        f"- Best on **genus@10**: {g_best} ({g_val:.4f})",
        f"- Best on **broad@10**: {b_best} ({b_val:.4f})",
    ])
    if "F1" in genus_rand or "F1" in broad_rand:
        lines.append(
            f"- MoE F1: genus@10={genus_rand.get('F1', float('nan')):.4f}, "
            f"broad@10={broad_rand.get('F1', float('nan')):.4f}",
        )
    lines.extend([
        f"- MoE F2: genus@10={f2_g:.4f}, broad@10={f2_b:.4f}",
        "",
        "### Leave-genus split (`split_leave_genus`)",
        "",
        "| View | Genus@10 | Broad@10 |",
        "|------|---------:|---------:|",
    ])

    genus_lg = pivot(rows, split_policy="leave_genus", label_field="genus", identity="medium")
    broad_lg = pivot(rows, split_policy="leave_genus", label_field="broad", identity="medium")
    for v in views:
        g = genus_lg.get(v, float("nan"))
        b = broad_lg.get(v, float("nan"))
        lines.append(f"| {v} | {g:.4f} | {b:.4f} |")

    lines.extend([
        "",
        "_Leave-genus tests retrieval when query genera are held out of the atlas split design._",
        "",
        "## Cross-label neighbors@10 (medium, random split)",
        "",
        "Fraction of top-10 neighbors with a **different** label (higher = more cross-label retrieval).",
        "",
        "| View | cross_genus@10 | cross_broad@10 |",
        "|------|---------------:|---------------:|",
    ])

    cross_genus = pivot(
        rows, split_policy="random", label_field="genus", identity="medium",
        metric_prefix="cross_genus_at_",
    )
    cross_broad = pivot(
        rows, split_policy="random", label_field="broad", identity="medium",
        metric_prefix="cross_broad_at_",
    )
    for v in views:
        cg = cross_genus.get(v, float("nan"))
        cb = cross_broad.get(v, float("nan"))
        lines.append(f"| {v} | {cg:.4f} | {cb:.4f} |")

    lines.extend([
        "",
        "## Identity hardness (random split, genus@10)",
        "",
        "| View | easy | medium | hard | very_hard |",
        "|------|-----:|-------:|-----:|----------:|",
    ])
    for v in views:
        vals = []
        for ident in ("easy", "medium", "hard", "very_hard"):
            p = pivot(rows, split_policy="random", label_field="genus",
                      identity=ident)
            vals.append(f"{p.get(v, float('nan')):.4f}")
        lines.append(f"| {v} | {' | '.join(vals)} |")

    if args.per_category.exists():
        pc = load_tsv(args.per_category)
        cats = sorted({r["broad_label"] for r in pc})
        lines.extend([
            "",
            "## Per-category broad@10 (medium, top categories)",
            "",
            "Rows: broad_label × feature view. Useful for slides on where MoE helps.",
            "",
        ])
        for cat in cats:
            lines.append(f"### `{cat}`")
            lines.append("")
            lines.append("| View | broad@10 | n_scored |")
            lines.append("|------|---------:|---------:|")
            sub = [r for r in pc if r["broad_label"] == cat]
            for r in sorted(sub, key=lambda x: x["feature_view"]):
                lines.append(
                    f"| {r['feature_view']} | {float(r['retrieval_at_k']):.4f} "
                    f"| {r['n_scored']} |"
                )
            lines.append("")

    lines.extend([
        "## Talking points",
        "",
        "1. **Pipeline is end-to-end**: 70k CDS, MoE F2 features, atlas A1, kNN eval vs composition baselines.",
        "2. **Genus vs broad tell different stories**: composition matches phylogeny (genus); "
        "broad labels from product-name rules align with codon/aa composition.",
        "3. **MoE F1/F2** — routing (F1) vs CLR-compressed (F2); compare to composition on genus and broad labels.",
        "4. **Caveats**: broad labels are rule-based (not eggNOG/HMMER); ~half of CDS are not broad-evaluable.",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
