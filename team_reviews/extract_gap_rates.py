#!/usr/bin/env python3
"""Extract gap-gene stats from LRC predictions → team_reviews/poster_data.json."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

NON_EVAL = {"", "unknown", "mixed-ambiguous", "no_pfam_support"}


def _correct(row: dict[str, str]) -> bool | None:
    tb = row.get("true_broad_label", "")
    pb = row.get("predicted_broad_label", "")
    if not tb or tb in NON_EVAL or not pb:
        return None
    if row.get("abstain", "").lower() in {"true", "1"}:
        return False
    return pb == tb


def _load_gap_correct(path: Path, method: str) -> tuple[dict[str, bool], int]:
    out: dict[str, bool] = {}
    n_gap = 0
    with open(path) as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if row.get("method") != method:
                continue
            if row.get("is_gap", "").lower() not in {"1", "true", "yes"}:
                continue
            n_gap += 1
            qid = row.get("query_cds_id") or row.get("cds_id") or ""
            ok = _correct(row)
            if ok is None:
                continue
            out[qid] = ok
    return out, n_gap


def gap_disagreement(path: Path) -> dict[str, int]:
    moe, _ = _load_gap_correct(path, "MoE_gap")
    comp, _ = _load_gap_correct(path, "BC3_aa")
    counts = {"both_correct": 0, "moe_only": 0, "comp_only": 0, "neither": 0}
    for qid in sorted(set(moe) & set(comp)):
        m_ok, c_ok = moe[qid], comp[qid]
        if m_ok and c_ok:
            counts["both_correct"] += 1
        elif m_ok and not c_ok:
            counts["moe_only"] += 1
        elif c_ok and not m_ok:
            counts["comp_only"] += 1
        else:
            counts["neither"] += 1
    return counts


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

    moe_map, _ = _load_gap_correct(args.predictions, "MoE_gap")
    comp_map, _ = _load_gap_correct(args.predictions, "BC3_aa")
    n_moe = len(moe_map)
    n_comp = len(comp_map)
    moe_rate = sum(moe_map.values()) / n_moe if n_moe else float("nan")
    comp_rate = sum(comp_map.values()) / n_comp if n_comp else float("nan")
    disagree = gap_disagreement(args.predictions)

    gate = {}
    if args.eval_json.is_file():
        ev = json.loads(args.eval_json.read_text())
        gate = (ev.get("methods") or {}).get("MoE_gap", {}).get("gap_gate") or {}

    payload = {
        "gap_dev": {
            "moe_correct_fraction": moe_rate,
            "comp_correct_fraction": comp_rate,
            "n_gap_moe": n_moe,
            "n_gap_comp": n_comp,
            "disagreement": disagree,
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
    print(f"  MoE gap correct: {moe_rate:.4f} (n={n_moe})")
    print(f"  Comp gap correct: {comp_rate:.4f} (n={n_comp})")
    print(f"  disagreement: {disagree}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
