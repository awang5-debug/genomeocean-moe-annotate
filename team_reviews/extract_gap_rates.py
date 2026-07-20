#!/usr/bin/env python3
"""Extract pooled gap-gene correct rates from LRC gap predictions → poster_data.json."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path


def pooled_correct(path: Path, method: str) -> tuple[float, int]:
    ok = n = 0
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("method") != method:
                continue
            if row.get("is_gap", "").lower() not in {"1", "true", "yes"}:
                continue
            tb = row.get("true_broad_label", "")
            pb = row.get("predicted_broad_label", "")
            if not tb or not pb or row.get("abstain", "").lower() in {"true", "1"}:
                continue
            ok += int(pb == tb)
            n += 1
    return (ok / n if n else float("nan")), n


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--predictions",
        type=Path,
        default=Path("phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_predictions.tsv"),
    )
    p.add_argument(
        "--eval-json",
        type=Path,
        default=Path("phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_eval.json"),
    )
    p.add_argument(
        "--out",
        type=Path,
        default=Path("team_reviews/poster_data.json"),
    )
    args = p.parse_args()
    moe, n_moe = pooled_correct(args.predictions, "MoE_gap")
    comp, n_comp = pooled_correct(args.predictions, "BC3_aa")
    gate = {}
    if args.eval_json.is_file():
        ev = json.loads(args.eval_json.read_text())
        gate = (ev.get("methods") or {}).get("MoE_gap", {}).get("gap_gate") or {}
    payload = {
        "gap_dev": {
            "moe_correct_fraction": moe,
            "comp_correct_fraction": comp,
            "n_gap_moe": n_moe,
            "n_gap_comp": n_comp,
            "genome_mean_delta": gate.get("delta_mean"),
            "ci_lo": gate.get("ci_lo"),
            "ci_hi": gate.get("ci_hi"),
            "source_predictions": str(args.predictions),
            "source_eval": str(args.eval_json),
        }
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {args.out}")
    print(f"  MoE gap correct: {moe:.4f} (n={n_moe})")
    print(f"  Comp gap correct: {comp:.4f} (n={n_comp})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
