#!/usr/bin/env python3
"""Fit calibration thresholds for MoE annotator v2 (calibration split only).

Writes ``phase0/calibration/calibration.json`` with L2 broad thresholds
derived from top-k neighbor purity on the calibration split.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("calibrate")


def _load_calibration_purities(per_query: Path, split_col: str) -> list[float]:
    """Return broad top-k vote fractions on calibration-split queries."""
    if not per_query.is_file():
        return []
    with open(per_query) as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t")]
    # Expect pre-filtered calibration run; fallback: all rows
    purities: list[float] = []
    for r in rows:
        try:
            purities.append(float(r.get("vote_fraction", r.get("topk_broad_purity", "0"))))
        except ValueError:
            continue
    return purities


def choose_threshold(
    purities: list[float],
    labels_correct: list[bool],
    *,
    target_precision: float,
    target_coverage: float,
) -> tuple[float | None, float, float, str]:
    """Grid-search purity threshold maximizing coverage at target precision.

    Returns (threshold_or_None, precision, coverage, fit_status).
    ``fit_status`` is ``ok`` only if some threshold meets target_precision
    **and** the best such operating point has coverage ≥ target_coverage.
    """
    if not purities:
        return None, float("nan"), float("nan"), "failed_no_data"
    pairs = sorted(zip(purities, labels_correct), key=lambda x: -x[0])
    best_t: float | None = None
    best_cov = -1.0
    best_prec = 0.0
    met_precision = False
    uniq = sorted(set(purities), reverse=True)
    for t in uniq:
        sel = [c for p, c in pairs if p >= t]
        if not sel:
            continue
        prec = sum(sel) / len(sel)
        cov = len(sel) / len(purities)
        if prec + 1e-12 >= target_precision:
            met_precision = True
            if cov >= best_cov:
                best_t, best_cov, best_prec = t, cov, prec
    if not met_precision or best_t is None:
        return None, float("nan"), 0.0, "failed_target"
    if best_cov + 1e-12 < target_coverage:
        return best_t, best_prec, best_cov, "failed_coverage"
    return best_t, best_prec, best_cov, "ok"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--annotations", type=Path,
                   default=Path("phase0/annotations/query_moe_v2_calibration.tsv"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/calibration/calibration.json"))
    p.add_argument("--feature-view", default="F7")
    p.add_argument("--target-precision-l2", type=float, default=0.85)
    p.add_argument("--target-coverage-l2", type=float, default=0.20)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    purities: list[float] = []
    correct: list[bool] = []
    if args.annotations.is_file():
        with open(args.annotations) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                try:
                    pur = float(r.get("topk_broad_purity", r.get("vote_fraction", "0")))
                except ValueError:
                    continue
                tb = r.get("true_broad_label", "")
                pb = r.get("predicted_broad_label", "")
                # Keep purity/correct paired; skip rows without evaluable ground truth.
                if not tb or tb in {"mixed-ambiguous", "hypothetical-uncharacterized"}:
                    continue
                if not pb:
                    continue
                purities.append(pur)
                correct.append(pb == tb)

    if len(purities) != len(correct):
        LOG.error("internal: purity/correct length mismatch %d vs %d",
                  len(purities), len(correct))
        return 1

    threshold, prec, cov, fit_status = choose_threshold(
        purities, correct,
        target_precision=args.target_precision_l2,
        target_coverage=args.target_coverage_l2,
    )

    # Deployable fallback when fit fails — annotator still needs a number, but
    # JSON must not look like a successful calibration.
    deploy_threshold = 0.72 if threshold is None else float(threshold)

    payload = {
        "schema_version": "0.2",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "calibration_split": "calibration",
        "primary_feature_view": args.feature_view,
        "fit_status": fit_status,
        "level_2_broad": {
            "target_precision": args.target_precision_l2,
            "target_coverage": args.target_coverage_l2,
            "chosen_threshold": threshold,
            "deploy_threshold": deploy_threshold,
            "achieved_precision_on_calibration": prec if prec == prec else None,
            "achieved_coverage_on_calibration": cov if cov == cov else None,
            "fit_status": fit_status,
            "notes": (
                "fit_status=ok only when precision and coverage targets both met. "
                "failed_coverage still stores the best precision-meeting gate as "
                "chosen_threshold and copies it to deploy_threshold (honest shortfall: "
                "coverage < target); Phase 1C sweep is the real operating-point check. "
                "failed_target / failed_no_data set chosen_threshold=null and "
                "deploy_threshold=0.72 fallback for v2 runs only."
                if fit_status != "ok" else
                "chosen_threshold meets both precision and coverage targets on calibration."
            ),
        },
        "level_3_family": {
            "target_precision": 0.90,
            "target_coverage_min": 0.05,
            "target_coverage_max": 0.10,
            "chosen_threshold": None,
            "fit_status": "not_fit",
            "notes": "Fit after family-label eval on calibration split; requires HMMER family labels.",
        },
        "confidence_score_definition": {
            "components": [
                "topk_broad_purity",
                "topk_family_purity",
                "hard_negative_margin_rank",
                "routing_entropy_penalty",
            ],
            "notes": "MoE-only v2; BC3_aa excluded from product score",
        },
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    LOG.info(
        "wrote %s fit_status=%s deploy_threshold=%.3f prec=%s cov=%s",
        args.output, fit_status, deploy_threshold,
        f"{prec:.3f}" if prec == prec else "nan",
        f"{cov:.3f}" if cov == cov else "nan",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
