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
        return list(csv.DictReader(f, delimiter="\t"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metrics", type=Path,
                   default=Path("phase0/retrieval/moe_native_metrics.tsv"))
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

    # Best MoE view: random | broad | medium | retrieval@10
    candidates: list[tuple[str, float, int]] = []
    for r in rows:
        if r.get("split_policy") != "random":
            continue
        if r.get("label_field") != "broad":
            continue
        if r.get("identity_setting") != "medium":
            continue
        if r.get("metric_name") != "retrieval_at_10_broad":
            continue
        view = r.get("feature_view") or r.get("baseline_name") or ""
        if not view:
            continue
        try:
            val = float(r["value"])
            n = int(r.get("n_scored", 0))
        except (ValueError, KeyError):
            continue
        candidates.append((view, val, n))

    candidates.sort(key=lambda x: -x[1])
    lines = [
        "# MoE-native retrieval summary",
        "",
        "Evaluates **MoE-derived views only** (F1–F7). Composition baselines excluded.",
        "",
        "## Views on disk",
        "",
    ]
    if manifest_views:
        lines.append(", ".join(f"`{v}`" for v in manifest_views))
    else:
        lines.append("_feature_manifest.json not found_")
    lines.extend(["", "## random | broad@10 | medium (ranked)", "", "| View | retrieval@10 | n_scored |", "|------|-------------:|---------:|"])
    for view, val, n in candidates:
        lines.append(f"| `{view}` | {val:.4f} | {n} |")

    if candidates:
        best, best_val, _ = candidates[0]
        lines.extend([
            "",
            "## Recommended PRIMARY_VIEW (prototype annotator)",
            "",
            f"**`{best}`** ({best_val:.4f} broad@10 on random split).",
            "",
            "Use for annotator:",
            "",
            "```bash",
            f"sbatch submit/p0a/run_annotate_moe.sh  # defaults to F7 if present, else F2",
            "```",
            "",
            "**Note:** F9 (window-level) and F10 (likelihood/OOD) not yet extracted.",
            "Re-run GPU extraction after pulling updated `eval_routing_fingerprint.py`.",
        ])
    else:
        lines.append("\n_No matching metric rows — check moe_native_metrics.tsv_")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
