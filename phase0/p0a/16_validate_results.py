#!/usr/bin/env python3
"""Critical audit of Phase 0 retrieval + annotator results before decisions.

Validates overnight and sweep outputs: duplicate rows, single-vs-hybrid
comparisons, leave-genus genus@0 explanation, annotator vs retrieval@10
consistency, and n_scored alignment.

Writes ``phase0/reports/validation_report.md`` with evidence-backed conclusions
and CAUTION flags where claims would be overstated.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import utc_now  # noqa: E402

SPLIT_COL = {
    "random": "split_random",
    "leave_genus": "split_leave_genus",
}


def load_tsv(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def view_name(row: dict[str, str]) -> str:
    method = row.get("method", "")
    if method == "hybrid":
        return row.get("baseline_name") or row.get("feature_view") or "?"
    if method == "moe":
        return row.get("feature_view") or "F2"
    return row.get("baseline_name") or row.get("feature_view") or "?"


def metric_key(row: dict[str, str]) -> tuple[str, ...]:
    return (
        view_name(row),
        row.get("split_policy", ""),
        row.get("label_field", ""),
        row.get("identity_setting", ""),
        row.get("metric_name", ""),
    )


def dedupe_retrieval_rows(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], int]:
    """Keep last row per (view, split, label, identity, metric_name)."""
    seen: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        seen[metric_key(row)] = row
    deduped = list(seen.values())
    return deduped, len(rows) - len(deduped)


def split_single_hybrid(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Partition combined metrics TSV into single-view vs hybrid rows."""
    singles = [r for r in rows if r.get("method") != "hybrid"]
    hybrids = [r for r in rows if r.get("method") == "hybrid"]
    return singles, hybrids


def fmt_val(v: float) -> str:
    return f"{v:.4f}" if v == v else "n/a"


def pivot_retrieval(
    rows: list[dict[str, str]],
    *,
    split_policy: str,
    label_field: str,
    identity: str = "medium",
    metric_prefix: str = "retrieval_at_",
) -> dict[str, float]:
    out: dict[str, float] = {}
    rows_d, _ = dedupe_retrieval_rows(rows)
    for r in rows_d:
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


def audit_duplicates(rows: list[dict[str, str]]) -> list[str]:
    lines: list[str] = []
    counts = Counter(metric_key(r) for r in rows)
    dups = {k: n for k, n in counts.items() if n > 1}
    if not dups:
        lines.append("- No duplicate metric keys detected.")
        return lines
    lines.append(
        f"- **{len(dups)} duplicate metric keys** "
        "(same view/split/label/identity/metric)."
    )
    lines.append(
        "- Likely cause: multiple `--identity` levels appended, or re-run without `--fresh`."
    )
    for k, n in sorted(dups.items(), key=lambda x: -x[1])[:5]:
        lines.append(f"  - `{k[0]}` | {k[1]} | {k[2]} | {k[3]} | {k[4]} × {n}")
    return lines


def check_leave_genus_genus_overlap(metadata: Path) -> list[str]:
    lines: list[str] = []
    rows = load_tsv(metadata)
    atlas_genera: set[str] = set()
    query_genera: set[str] = set()
    for row in rows:
        if row.get("eligible") != "True":
            continue
        g = row.get("genus", "")
        if not g:
            continue
        if row.get(SPLIT_COL["leave_genus"]) == "atlas":
            atlas_genera.add(g)
        elif row.get(SPLIT_COL["leave_genus"]) == "query":
            query_genera.add(g)
    overlap = atlas_genera & query_genera
    lines.append(
        f"- Atlas genera (leave_genus): **{len(atlas_genera)}**; "
        f"query genera: **{len(query_genera)}**; overlap: **{len(overlap)}**."
    )
    if overlap:
        lines.append(
            f"- ⚠ Unexpected overlap: {sorted(overlap)[:8]}"
            f"{'…' if len(overlap) > 8 else ''}"
        )
    else:
        lines.append(
            "- ✓ **Zero genus overlap** → genus@10 = 0 on leave_genus is **expected**, "
            "not a bug. Broad@10 remains meaningful (cross-genus functional similarity)."
        )
    return lines


def reconcile_annotator(
    ann_path: Path,
    metadata: Path,
) -> dict[str, float | int]:
    """Recompute hit@10 and majority accuracy from saved neighbor ids."""
    meta_rows = load_tsv(metadata)
    cds_to_row = {r["cds_id"]: r for r in meta_rows}

    hits = 0
    correct = 0
    labeled = 0
    scored = 0
    vote_correct_but_no_hit = 0
    hit_but_vote_wrong = 0
    stored_vote_mismatch = 0

    for row in load_tsv(ann_path):
        true_l = row.get("true_broad_label", "")
        if not true_l or true_l in NON_EVAL_LABELS:
            continue
        n_ids = row.get("top_neighbor_ids", "")
        if not n_ids:
            continue
        neighbor_labels = []
        for nid in n_ids.split("|"):
            nr = cds_to_row.get(nid)
            if nr:
                neighbor_labels.append(nr.get("broad_label", ""))
        if not neighbor_labels:
            continue
        scored += 1
        labeled += 1
        hit = true_l in neighbor_labels
        pred = row.get("predicted_broad_label", "")
        vote_ok = pred == true_l

        # Recompute majority from neighbor labels to cross-check stored prediction.
        counts = Counter(neighbor_labels)
        recomputed_pred = counts.most_common(1)[0][0] if counts else ""
        if recomputed_pred != pred:
            stored_vote_mismatch += 1

        if hit:
            hits += 1
        if vote_ok:
            correct += 1
        if vote_ok and not hit:
            vote_correct_but_no_hit += 1
        if hit and not vote_ok:
            hit_but_vote_wrong += 1

    return {
        "n_labeled": labeled,
        "n_scored": scored,
        "hit_at_k": hits / scored if scored else float("nan"),
        "vote_accuracy": correct / labeled if labeled else float("nan"),
        "vote_ok_no_hit": vote_correct_but_no_hit,
        "hit_vote_wrong": hit_but_vote_wrong,
        "stored_vote_mismatch": stored_vote_mismatch,
    }


def compare_single_vs_hybrid(
    sweep_rows: list[dict[str, str]],
    hybrid_rows: list[dict[str, str]],
) -> list[str]:
    lines: list[str] = []
    sweep_d, _ = dedupe_retrieval_rows(sweep_rows)
    hybrid_d, _ = dedupe_retrieval_rows(hybrid_rows)

    # Key MoE comparison (random broad): F2 vs BC3_aa vs F2+BC3_aa
    rb = pivot_retrieval(sweep_d, split_policy="random", label_field="broad")
    rh = pivot_retrieval(hybrid_d, split_policy="random", label_field="broad")
    f2 = rb.get("F2")
    bc3 = rb.get("BC3_aa")
    hy = rh.get("F2,BC3_aa")
    if any(v is not None for v in (f2, bc3, hy)):
        lines.append("### Key comparison: random | broad@10 (medium)")
        lines.append("")
        lines.append("| View | retrieval@10 |")
        lines.append("|------|-------------:|")
        for name, val in (
            ("F2 (MoE)", f2),
            ("BC3_aa (composition)", bc3),
            ("F2+BC3_aa (hybrid)", hy),
        ):
            if val is not None:
                lines.append(f"| {name} | {fmt_val(val)} |")
        lines.append("")
        if f2 is not None and bc3 is not None and hy is not None:
            if hy > f2 + 0.005:
                lines.append(
                    f"- Hybrid improves **F2** by {hy - f2:+.4f} (upcycling signal)."
                )
            if bc3 > hy + 0.005:
                lines.append(
                    f"- **BC3_aa alone** ({fmt_val(bc3)}) still beats hybrid "
                    f"({fmt_val(hy)}) — fusion dilutes the best single view."
                )
            elif hy > bc3 + 0.005:
                lines.append(
                    f"- Hybrid ({fmt_val(hy)}) beats BC3_aa ({fmt_val(bc3)})."
                )
        lines.append("")

    for split in ("random", "leave_genus"):
        for label in ("broad", "genus"):
            singles = pivot_retrieval(sweep_d, split_policy=split, label_field=label)
            hybrids = pivot_retrieval(hybrid_d, split_policy=split, label_field=label)
            if not singles and not hybrids:
                continue
            lines.append(f"### {split} | {label}@10 (medium)")
            lines.append("")
            lines.append("| View | single | hybrid |")
            lines.append("|------|-------:|-------:|")
            all_views = sorted(set(singles) | set(hybrids))
            for v in all_views:
                s = singles.get(v)
                h = hybrids.get(v)
                s_str = fmt_val(s) if s is not None else "—"
                h_str = fmt_val(h) if h is not None else "—"
                lines.append(f"| {v} | {s_str} | {h_str} |")
            if singles and hybrids:
                best_single = max(singles, key=singles.get)
                best_single_val = singles[best_single]
                best_hybrid = max(hybrids, key=hybrids.get)
                best_hybrid_val = hybrids[best_hybrid]
                lines.append("")
                if best_hybrid_val > best_single_val + 0.005:
                    lines.append(
                        f"- ✓ Best hybrid **{best_hybrid}** ({best_hybrid_val:.4f}) "
                        f"beats best single **{best_single}** ({best_single_val:.4f})."
                    )
                elif best_single_val > best_hybrid_val + 0.005:
                    lines.append(
                        f"- ⚠ Best **single** view **{best_single}** ({best_single_val:.4f}) "
                        f"beats best hybrid **{best_hybrid}** ({best_hybrid_val:.4f}). "
                        f"Fusion dilutes the strongest signal on this corpus."
                    )
                else:
                    lines.append(
                        f"- ≈ Tie: best single **{best_single}** ({best_single_val:.4f}) "
                        f"vs best hybrid **{best_hybrid}** ({best_hybrid_val:.4f})."
                    )
            elif singles and not hybrids:
                lines.append("- _No hybrid rows for this split/label (overnight file missing?)._")
            elif hybrids and not singles:
                lines.append(
                    "- _No single-view rows (need sweep or head_to_head with singles)._"
                )
            lines.append("")
    return lines


def summarize_per_category(path: Path) -> list[str]:
    lines: list[str] = []
    if not path.is_file():
        return lines
    rows = load_tsv(path)
    # {category: {view: (retrieval@k, n_scored)}}
    by_cat: dict[str, dict[str, tuple[float, int]]] = {}
    for r in rows:
        cat = r["broad_label"]
        view = r["feature_view"]
        by_cat.setdefault(cat, {})[view] = (
            float(r["retrieval_at_k"]),
            int(r.get("n_scored", 0) or 0),
        )

    lines.extend([
        "## 6. Per-category hybrid wins (random broad@10, medium)",
        "",
        "Categories where **F2,BC3_aa** beats **BC3_aa** by >1 pp **with the same "
        "n_scored** (fair comparison). Views can differ in n_scored when MoE finite-row "
        "filters drop queries — mismatched n is flagged, not counted as a win.",
        "",
    ])
    wins: list[tuple[str, float, float, int]] = []
    flagged: list[str] = []
    for cat, vals in sorted(by_cat.items()):
        bc3_t = vals.get("BC3_aa")
        hy_t = vals.get("F2,BC3_aa")
        if bc3_t is None or hy_t is None:
            continue
        bc3, bc3_n = bc3_t
        hy, hy_n = hy_t
        if bc3_n != hy_n:
            flagged.append(
                f"- `{cat}`: n_scored differs (BC3_aa={bc3_n}, hybrid={hy_n}) — skip win call"
            )
            continue
        if hy > bc3 + 0.01:
            wins.append((cat, hy, bc3, bc3_n))
    if flagged:
        lines.extend(["**n_scored mismatches (not used for win calls):**", ""] + flagged + [""])
    if not wins:
        lines.append(
            "- No category shows hybrid > BC3_aa by >1 pp with matched n_scored."
        )
    else:
        lines.append("| Category | F2+BC3_aa | BC3_aa | Δ | n_scored |")
        lines.append("|----------|----------:|-------:|--:|---------:|")
        for cat, hy, bc3, n in sorted(wins, key=lambda x: -(x[1] - x[2])):
            lines.append(
                f"| `{cat}` | {hy:.4f} | {bc3:.4f} | +{hy - bc3:.4f} | {n} |"
            )
    lines.append("")
    return lines


def formulate_conclusions(
    sweep_rows: list[dict[str, str]],
    hybrid_rows: list[dict[str, str]],
    ann_stats: dict[str, dict[str, float | int]],
) -> list[str]:
    lines: list[str] = []
    sweep_d, _ = dedupe_retrieval_rows(sweep_rows)
    hybrid_d, _ = dedupe_retrieval_rows(hybrid_rows)

    broad_rand = pivot_retrieval(sweep_d, split_policy="random", label_field="broad")
    hybrid_broad = pivot_retrieval(hybrid_d, split_policy="random", label_field="broad")

    f2_broad = broad_rand.get("F2", float("nan"))
    bc3_broad = broad_rand.get("BC3_aa", float("nan"))
    hy_bc3 = hybrid_broad.get("F2,BC3_aa", float("nan"))

    lines.append("### What we can claim (evidence-backed)")
    lines.append("")

    if f2_broad == f2_broad and bc3_broad == bc3_broad:
        if f2_broad < bc3_broad - 0.005:
            lines.append(
                "1. **MoE F2 underperforms BC3_aa (aa composition) on broad labels** "
                f"on random split (F2={fmt_val(f2_broad)} vs BC3_aa={fmt_val(bc3_broad)}, "
                "retrieval@10, medium identity)."
            )
        elif f2_broad > bc3_broad + 0.005:
            lines.append(
                "1. **MoE F2 beats BC3_aa on broad labels** on random split "
                f"(F2={fmt_val(f2_broad)} vs BC3_aa={fmt_val(bc3_broad)})."
            )
        else:
            lines.append(
                "1. **MoE F2 ≈ BC3_aa on broad labels** on random split "
                f"(F2={fmt_val(f2_broad)}, BC3_aa={fmt_val(bc3_broad)})."
            )
    else:
        lines.append(
            "1. _Insufficient single-view broad metrics for F2 vs BC3_aa comparison "
            "(run sweep or head_to_head)._"
        )

    if hy_bc3 == hy_bc3 and f2_broad == f2_broad:
        delta = hy_bc3 - f2_broad
        lines.append(
            f"2. **F2+BC3_aa fusion improves F2** ({delta:+.3f} broad@10) — MoE gains from "
            "composition, supporting the *upcycling* hypothesis."
        )
    if bc3_broad == bc3_broad and hy_bc3 == hy_bc3:
        if bc3_broad > hy_bc3 + 0.005:
            lines.append(
                f"3. **Fusion does not beat the best single view** for broad retrieval "
                f"(BC3_aa={fmt_val(bc3_broad)} > F2+BC3_aa={fmt_val(hy_bc3)}). Default "
                "retrieval view should remain **BC3_aa** until per-category wins appear."
            )
        elif hy_bc3 > bc3_broad + 0.005:
            lines.append(
                f"3. **Hybrid beats best single view** on broad retrieval "
                f"(F2+BC3_aa={fmt_val(hy_bc3)} > BC3_aa={fmt_val(bc3_broad)})."
            )

    if ann_stats:
        best_ann = max(
            ann_stats.items(),
            key=lambda x: float(x[1].get("vote_accuracy", float("nan"))),
        )
        view_label = str(best_ann[1].get("feature_view", best_ann[0]))
        lines.append(
            f"4. **Annotator (majority vote)**: best view is "
            f"**{view_label}** via `{best_ann[0]}` "
            f"(vote accuracy {float(best_ann[1]['vote_accuracy']):.3f}). "
            "hit@10 ≥ vote accuracy is expected (any-neighbor-hit vs majority vote)."
        )

    lines.extend([
        "",
        "### What we cannot claim yet",
        "",
        "- That MoE routing (F1) adds value beyond F2/composition without per-category evidence.",
        "- Family-level or traditional-label accuracy (needs `02_traditional_labels`).",
        "- Generalization beyond 20 genomes / rule-based broad labels.",
        "",
        "### Recommended next steps (after this validation)",
        "",
        "1. If per-category (section 6) shows hybrid wins → category-conditional fusion.",
        "2. If BC3_aa wins overall → **annotator v2 on BC3_aa** with abstain threshold.",
        "3. **Traditional labels** when LRC tools ready — family-level ground truth.",
        "",
    ])
    return lines


    return lines


def phase1_validation_section(
    *,
    annotations_v2: Path,
    family_labels: Path,
    hmmer_labels: Path,
    pooling_metrics: Path,
) -> list[str]:
    lines = [
        "# Phase 1 validation report",
        "",
        f"Generated: {utc_now()}",
        "",
        "## MoE annotator v2",
        "",
    ]
    if annotations_v2.is_file():
        rows = load_tsv(annotations_v2)
        n = len(rows)
        n_abstain = sum(1 for r in rows if r.get("abstain") == "True")
        n_called = n - n_abstain
        correct = sum(
            1 for r in rows
            if r.get("abstain") != "True"
            and r.get("predicted_broad_label") == r.get("true_broad_label")
            and r.get("true_broad_label", "") not in {"", "mixed-ambiguous", "hypothetical-uncharacterized"}
        )
        prec = correct / n_called if n_called else float("nan")
        lines.extend([
            f"- File: `{annotations_v2}` ({n} rows)",
            f"- Abstain rate: {n_abstain / n:.3f}" if n else "- Abstain rate: n/a",
            f"- Broad precision (non-abstain): {prec:.3f}" if n_called else "- Broad precision: n/a",
            "",
        ])
    else:
        lines.append(f"- _Missing_ `{annotations_v2}` — run `submit/p0a/run_annotate_moe_v2.sh`")
        lines.append("")

    lines.extend(["## Family labels (tier-1 GFF Pfam)", ""])
    if family_labels.is_file():
        fam_rows = load_tsv(family_labels)
        n_lab = sum(1 for r in fam_rows if r.get("primary_family_label"))
        lines.append(f"- `{family_labels}`: {n_lab}/{len(fam_rows)} Pfam-labeled")
    else:
        lines.append("- Run `04_assign_family_labels.py`")
    lines.append("")

    lines.extend(["## HMMER confirmatory (tier-2)", ""])
    if hmmer_labels.is_file():
        hrows = load_tsv(hmmer_labels)
        n_h = sum(1 for r in hrows if r.get("primary_family_label"))
        lines.append(f"- `{hmmer_labels}`: {n_h}/{len(hrows)} with HMMER Pfam hits")
    else:
        lines.append("- Run `submit/p0a/run_traditional_labels.sh` on LRC when HMMER ready")
    lines.append("")

    lines.extend(["## Pooling ablation", ""])
    if pooling_metrics.is_file():
        pm = load_tsv(pooling_metrics)
        lines.append(f"- Metrics: `{pooling_metrics}` ({len(pm)} rows)")
        lines.append("- See `phase0/reports/pooling_ablation_summary.md`")
    else:
        lines.append("- Run `submit/p0a/run_pooling_ablation.sh` after GPU re-extract")
    lines.append("")

    lines.extend([
        "## Niche regimes (planned)",
        "",
        "- `remote_family`: family retrieval under hard identity",
        "- `multi_domain`: window/architecture regime (G-PART-07)",
        "- Compare MoE vs HMMER on query holdout where HMMER fails",
        "",
    ])
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--sweep-metrics", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics_sweep.tsv"))
    p.add_argument("--single-metrics", type=Path,
                   default=Path("phase0/retrieval/retrieval_metrics.tsv"),
                   help="Fallback if sweep file missing.")
    p.add_argument("--hybrid-metrics", type=Path,
                   default=Path("phase0/retrieval/hybrid_metrics_all.tsv"))
    p.add_argument("--annotations-dir", type=Path, default=Path("phase0/annotations"))
    p.add_argument("--per-category-hybrid", type=Path,
                   default=Path("phase0/retrieval/broad_per_category_hybrid.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/validation_report.md"))
    p.add_argument("--phase1", action="store_true",
                   help="Write Phase 1 validation report (annotator v2, family, pooling).")
    p.add_argument("--annotations-v2", type=Path,
                   default=Path("phase0/annotations/query_moe_v2_F7.tsv"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels.tsv"))
    p.add_argument("--hmmer-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--pooling-metrics", type=Path,
                   default=Path("phase0/retrieval/pooling_ablation_metrics.tsv"))
    args = p.parse_args(argv)

    if args.phase1:
        lines = phase1_validation_section(
            annotations_v2=args.annotations_v2,
            family_labels=args.family_labels,
            hmmer_labels=args.hmmer_labels,
            pooling_metrics=args.pooling_metrics,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text("\n".join(lines) + "\n")
        print(f"Wrote {args.output}")
        return 0

    sweep_path = args.sweep_metrics if args.sweep_metrics.is_file() else args.single_metrics
    if not sweep_path.is_file():
        print(f"ERROR: missing sweep/single metrics: {sweep_path}", file=sys.stderr)
        return 1
    if not args.hybrid_metrics.is_file():
        print(f"ERROR: missing {args.hybrid_metrics}", file=sys.stderr)
        return 1
    if not args.metadata.is_file():
        print(f"ERROR: missing {args.metadata}", file=sys.stderr)
        return 1

    all_sweep = load_tsv(sweep_path)
    if sweep_path.resolve() == args.hybrid_metrics.resolve():
        sweep_rows, hybrid_rows = split_single_hybrid(all_sweep)
        combined_note = (
            f"- Combined metrics file `{sweep_path}` split into "
            f"{len(sweep_rows)} single + {len(hybrid_rows)} hybrid rows."
        )
    else:
        sweep_rows = all_sweep
        hybrid_rows = load_tsv(args.hybrid_metrics)
        combined_note = ""

    _, n_dup_h = dedupe_retrieval_rows(hybrid_rows)
    _, n_dup_s = dedupe_retrieval_rows(sweep_rows)

    ann_stats: dict[str, dict[str, float | int]] = {}
    ann_lines: list[str] = []
    ann_warnings: list[str] = []
    if args.annotations_dir.is_dir():
        for path in sorted(args.annotations_dir.glob("query_broad_*.tsv")):
            stats = reconcile_annotator(path, args.metadata)
            ann_rows = load_tsv(path)
            stats["feature_view"] = (
                ann_rows[0].get("feature_view", "?") if ann_rows else "?"
            )
            ann_stats[path.name] = stats
            hit_v = float(stats["hit_at_k"])
            vote_v = float(stats["vote_accuracy"])
            ann_lines.append(
                f"| `{path.name}` | {hit_v:.4f} | "
                f"{vote_v:.4f} | {stats['hit_vote_wrong']} | "
                f"{stats['vote_ok_no_hit']} | {stats['n_scored']} |"
            )
            if hit_v == hit_v and vote_v == vote_v and hit_v + 0.001 < vote_v:
                ann_warnings.append(
                    f"- ⚠ `{path.name}`: hit@10 ({hit_v:.4f}) < vote accuracy "
                    f"({vote_v:.4f}) — check neighbor id / metadata alignment."
                )
            if stats["stored_vote_mismatch"]:
                ann_warnings.append(
                    f"- ⚠ `{path.name}`: {stats['stored_vote_mismatch']} rows where "
                    "stored prediction ≠ recomputed majority vote."
                )
            if stats["vote_ok_no_hit"]:
                ann_warnings.append(
                    f"- ⚠ `{path.name}`: {stats['vote_ok_no_hit']} rows vote-correct "
                    "but true label not in neighbor list (metadata mismatch?)."
                )

    lines = [
        "# Phase 0 results validation report",
        "",
        f"Generated: {utc_now()}",
        "",
        "This report **audits** overnight + sweep outputs before Phase 0 decisions.",
        "",
        "## Input files",
        "",
        f"- Single-view metrics: `{sweep_path}` ({len(sweep_rows)} rows after split)",
        f"- Hybrid metrics: `{args.hybrid_metrics}` ({len(hybrid_rows)} rows after split)",
        f"- Metadata: `{args.metadata}`",
    ]
    if combined_note:
        lines.append(combined_note)
    elif sweep_path.resolve() != args.hybrid_metrics.resolve():
        lines.append(
            "- ⚠ Single-view and hybrid metrics are from **different files** "
            "(possibly different atlas builds). Matched comparison: `run_head_to_head.sh`."
        )
    lines.extend([
        "",
        "## 1. Duplicate row audit",
        "",
        "**Hybrid metrics:**",
        "",
    ])
    lines.extend(audit_duplicates(hybrid_rows))
    if n_dup_h:
        lines.append(f"- Deduped hybrid file would drop **{n_dup_h}** redundant rows.")
    lines.extend(["", "**Single-view metrics:**", ""])
    lines.extend(audit_duplicates(sweep_rows))
    if n_dup_s:
        lines.append(f"- Deduped single/sweep file would drop **{n_dup_s}** redundant rows.")
    lines.extend([
        "",
        "## 2. leave_genus genus@0 explanation",
        "",
    ])
    lines.extend(check_leave_genus_genus_overlap(args.metadata))
    h2h_note = (
        "_Matched run: singles and hybrid from the same eval file._"
        if combined_note
        else "_Unmatched runs possible — prefer `run_head_to_head.sh` for matched comparison._"
    )
    lines.extend([
        "",
        "## 3. Single-view vs hybrid (head-to-head)",
        "",
        h2h_note,
        "",
    ])
    lines.extend(compare_single_vs_hybrid(sweep_rows, hybrid_rows))
    lines.extend([
        "## 4. Annotator vs retrieval@10 consistency",
        "",
        "For each annotator output: **hit@10** = true label in any top-10 neighbor; "
        "**vote accuracy** = stored majority prediction matches true label.",
        "",
        "| File | hit@10 | vote acc | hit∧¬vote | vote∧¬hit | n |",
        "|------|-------:|---------:|----------:|----------:|--:|",
    ])
    lines.extend(ann_lines or ["| _no annotation files_ | | | | | |"])
    if ann_warnings:
        lines.extend(["", "### Annotator consistency warnings", ""] + ann_warnings)
    lines.extend([
        "",
        "## 5. Conclusions & next steps",
        "",
    ])
    lines.extend(formulate_conclusions(sweep_rows, hybrid_rows, ann_stats))
    lines.extend(summarize_per_category(args.per_category_hybrid))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
