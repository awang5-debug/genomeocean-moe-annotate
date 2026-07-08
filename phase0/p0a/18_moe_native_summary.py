#!/usr/bin/env python3
"""Summarize MoE-native retrieval metrics and recommend PRIMARY_VIEW."""

from __future__ import annotations

import argparse
import csv
import json
import logging
from pathlib import Path

LOG = logging.getLogger("moe_native_summary")


def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    dedup: dict[tuple[str, ...], dict[str, str]] = {}
    for r in rows:
        key = (
            r.get("feature_view", ""),
            r.get("split_policy", ""),
            r.get("label_field", ""),
            r.get("identity_setting", ""),
            r.get("metric_name", ""),
            r.get("topk", ""),
            r.get("method", ""),
        )
        if key in dedup:
            prev = dedup[key]
            if prev.get("value") != r.get("value"):
                raise ValueError(f"inconsistent duplicate metric row for key={key}")
            continue
        dedup[key] = r
    return list(dedup.values())


def rank_random_broad(
    rows: list[dict[str, str]], identity: str,
) -> list[tuple[str, float, int]]:
    candidates: list[tuple[str, float, int]] = []
    for r in rows:
        if r.get("split_policy") != "random":
            continue
        if r.get("label_field") != "broad":
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("metric_name") != "retrieval_at_10_broad":
            continue
        view = r.get("feature_view") or ""
        if not view:
            continue
        try:
            candidates.append((view, float(r["value"]), int(r.get("n_scored", 0))))
        except (ValueError, KeyError):
            continue
    candidates.sort(key=lambda x: -x[1])
    return candidates


def identity_ladder_table(
    rows: list[dict[str, str]], view: str,
) -> list[str]:
    lines = [
        f"### `{view}` across identity (random | broad@10)",
        "",
        "| identity | retrieval@10 | n_scored |",
        "|----------|-------------:|---------:|",
    ]
    for identity in ("medium", "hard", "very_hard"):
        val = None
        n = 0
        for r in rows:
            if (r.get("split_policy") == "random"
                    and r.get("label_field") == "broad"
                    and r.get("identity_setting") == identity
                    and r.get("metric_name") == "retrieval_at_10_broad"
                    and r.get("feature_view") == view):
                val = float(r["value"])
                n = int(r.get("n_scored", 0))
        if val is not None:
            lines.append(f"| {identity} | {val:.4f} | {n} |")
    lines.append("")
    return lines


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path,
                   default=Path("phase0/retrieval/moe_native_metrics.tsv"))
    p.add_argument("--hard-metrics", type=Path, default=None,
                   help="Optional moe_hard_identity_metrics.tsv for cross-link.")
    p.add_argument("--manifest", type=Path,
                   default=Path("phase0/features/feature_manifest.json"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/moe_native_summary.md"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.metrics.is_file():
        LOG.error("missing metrics: %s", args.metrics)
        return 1

    rows = load_rows(args.metrics)
    manifest_views: list[str] = []
    if args.manifest.is_file():
        with open(args.manifest) as f:
            manifest_views = sorted(json.load(f).get("views", {}).keys())

    candidates = rank_random_broad(rows, "medium")
    lines = [
        "# MoE-native retrieval summary",
        "",
        "Evaluates **MoE-derived views only** (F1/F2/F3/F4/F5/F7/F9 variants). Composition baselines excluded.",
        "",
        "## Views on disk",
        "",
    ]
    if manifest_views:
        lines.append(", ".join(f"`{v}`" for v in manifest_views))
    else:
        lines.append("_feature_manifest.json not found_")

    lines.extend([
        "",
        "## random | broad@10 | medium (ranked)",
        "",
        "| View | retrieval@10 | n_scored |",
        "|------|-------------:|---------:|",
    ])
    for view, val, n in candidates:
        lines.append(f"| `{view}` | {val:.4f} | {n} |")

    # Identity ladder for top MoE views
    top_views = [v for v, _, _ in candidates[:3]]
    if top_views:
        lines.extend(["", "## Identity ladder (stricter paralog masking)", ""])
        for view in top_views:
            lines.extend(identity_ladder_table(rows, view))

    if candidates:
        best, best_val, _ = candidates[0]
        lines.extend([
            "",
            "## Recommended PRIMARY_VIEW (prototype annotator)",
            "",
            f"**`{best}`** ({best_val:.4f} broad@10 random/medium).",
            "",
            "Also check `phase0/reports/moe_hard_identity_summary.md` for MoE vs "
            "BC3_aa at hard/very_hard identity.",
        ])
    else:
        lines.append("\n_No medium-identity rows — check moe_native_metrics.tsv_")

    if args.hard_metrics and args.hard_metrics.is_file():
        lines.extend(["", "_Hard-identity MoE vs BC3_aa report written separately._"])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
