#!/usr/bin/env python3
"""Evaluate Phase 2 selective annotator arms on a common query population.

Reports broad precision–coverage (confirmatory), family as supporting, remote
identity strata, and power-floor checks. Does not retune thresholds.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.phase2_annotator_config import (  # noqa: E402
    MIN_CONFIRM_GENOMES_WITH_GAP,
    MIN_GAP_QUERIES_CONFIRM,
    PRODUCT_OUTCOMES,
    REMOTE_COVERAGE_MIN,
    REMOTE_IDENTITY_MAX,
    TARGET_BROAD_COVERAGE,
    TARGET_BROAD_PRECISION,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_eval")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _f(row: dict[str, str], key: str, default: float = float("nan")) -> float:
    raw = row.get(key, "")
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def selective_metrics(
    rows: list[dict[str, str]],
    *,
    true_key: str,
    pred_key: str,
    abstain_key: str = "abstain",
) -> dict:
    elig = [
        r for r in rows
        if r.get(true_key) and r.get(true_key) not in NON_EVAL_LABELS
    ]
    if not elig:
        return {"n_eligible": 0, "precision": None, "coverage": 0.0, "n_called": 0}
    called = [
        r for r in elig
        if r.get(abstain_key, "False") not in {"True", "true", "1"} and r.get(pred_key)
    ]
    cov = len(called) / len(elig)
    if not called:
        return {
            "n_eligible": len(elig), "precision": None,
            "coverage": 0.0, "n_called": 0,
        }
    n_ok = sum(1 for r in called if r[pred_key] == r[true_key])
    return {
        "n_eligible": len(elig),
        "n_called": len(called),
        "precision": n_ok / len(called),
        "coverage": cov,
        "n_correct": n_ok,
    }


def remote_stratum(row: dict[str, str]) -> str:
    ident = _f(row, "max_atlas_identity", _f(row, "aa_identity"))
    cover = _f(row, "max_atlas_coverage", _f(row, "aa_coverage", 1.0))
    if math.isfinite(ident) and ident <= REMOTE_IDENTITY_MAX and (
        not math.isfinite(cover) or cover >= REMOTE_COVERAGE_MIN
    ):
        return "remote_le_35"
    return "other"


def power_status(n_gap: int, n_genomes_with_gap: int, *, confirmation: bool) -> str:
    if not confirmation:
        return "development"
    if n_gap < MIN_GAP_QUERIES_CONFIRM or n_genomes_with_gap < MIN_CONFIRM_GENOMES_WITH_GAP:
        return "underpowered"
    return "powered"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--predictions", type=Path, required=True,
                   help="Per-CDS predictions with method column")
    p.add_argument("--calibration", type=Path, required=True)
    p.add_argument("--role", choices=("development", "confirmation"), required=True)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/phase2_coverage_annotator.md"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.predictions, args.calibration):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1
    cal = json.loads(args.calibration.read_text())
    rows = _rows(args.predictions)
    thr = (cal.get("fit") or {}).get("threshold")
    cal_sha = file_sha256(args.calibration)

    # Refuse unbound confirmation/dev predictions (B3).
    pred_cal = {r.get("calibration_sha256", "") for r in rows if r.get("calibration_sha256")}
    thr_applied = {r.get("threshold_applied", "") for r in rows if r.get("threshold_applied")}
    if not pred_cal or "" in pred_cal:
        LOG.error(
            "predictions must carry calibration_sha256 matching the locked "
            "calibration file on every row"
        )
        return 1
    if cal_sha not in pred_cal or len(pred_cal) > 1:
        LOG.error(
            "predictions calibration_sha256 mismatch: expected %s got %s",
            cal_sha, pred_cal,
        )
        return 1
    if thr is not None:
        if not thr_applied:
            LOG.error(
                "calibration fit.threshold=%s but predictions lack threshold_applied",
                thr,
            )
            return 1
        expected_thr = f"{float(thr):.6f}"
        normalized = {f"{float(t):.6f}" for t in thr_applied if t != ""}
        if expected_thr not in normalized or len(normalized) > 1:
            LOG.error(
                "threshold_applied mismatch: expected %s got %s",
                expected_thr, thr_applied,
            )
            return 1

    by_method: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_method[r.get("method", "unknown")].append(r)

    # Gap power uses unique queries (predictions may repeat across methods).
    gap_qids = {
        r.get("query_cds_id") or r.get("cds_id", "")
        for r in rows
        if r.get("is_gap", "").lower() in {"1", "true", "yes"}
        and (r.get("query_cds_id") or r.get("cds_id"))
    }
    genomes_gap = {
        r.get("genome_id", "")
        for r in rows
        if r.get("is_gap", "").lower() in {"1", "true", "yes"} and r.get("genome_id")
    }
    power = power_status(
        len(gap_qids), len(genomes_gap),
        confirmation=(args.role == "confirmation"),
    )

    method_summaries = {}
    for method, mrows in sorted(by_method.items()):
        broad = selective_metrics(
            mrows, true_key="true_broad_label", pred_key="predicted_broad_label",
        )
        family = selective_metrics(
            mrows, true_key="true_family_label", pred_key="predicted_family_label",
        )
        remote_rows = [r for r in mrows if remote_stratum(r) == "remote_le_35"]
        remote_broad = selective_metrics(
            remote_rows, true_key="true_broad_label",
            pred_key="predicted_broad_label",
        )
        method_summaries[method] = {
            "broad": broad,
            "family_supporting": family,
            "remote_le_35_broad": remote_broad,
            "n": len(mrows),
        }

    target_prec = cal.get("target_precision", TARGET_BROAD_PRECISION)
    target_cov = cal.get("target_coverage", TARGET_BROAD_COVERAGE)

    sidecar = {
        "claim": "phase2_coverage_annotator",
        "role": args.role,
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "calibration_sha256": cal_sha,
        "predictions_sha256": file_sha256(args.predictions),
        "gap_rule_sha256": cal.get("gap_rule_sha256"),
        "locked_threshold": thr,
        "threshold_binding": "required_on_predictions",
        "power_status": power,
        "n_gap_queries": len(gap_qids),
        "n_genomes_with_gap": len(genomes_gap),
        "min_gap_queries_confirm": MIN_GAP_QUERIES_CONFIRM,
        "min_confirm_genomes_with_gap": MIN_CONFIRM_GENOMES_WITH_GAP,
        "target_broad_precision": target_prec,
        "target_broad_coverage": target_cov,
        "methods": method_summaries,
        "product_outcomes_enumerated": list(PRODUCT_OUTCOMES),
        "confirmatory_endpoint": "broad",
        "family_is_supporting_only": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")

    lines = [
        f"# Phase 2 coverage annotator ({args.role})",
        "",
        f"power_status=`{power}` n_gap={len(gap_qids)} "
        f"genomes_with_gap={len(genomes_gap)}",
        "",
        "Confirmatory endpoint: **broad** precision–coverage. "
        "Family = supporting sequence-family utility.",
        "",
        "| method | broad prec | broad cov | family prec | family cov | remote broad prec |",
        "|--------|-----------:|----------:|------------:|-----------:|------------------:|",
    ]
    for method, block in method_summaries.items():
        b, f, r = block["broad"], block["family_supporting"], block["remote_le_35_broad"]

        def fmt(x):
            return f"{x:.4f}" if isinstance(x, float) else "—"

        lines.append(
            f"| `{method}` | {fmt(b.get('precision'))} | {fmt(b.get('coverage'))} | "
            f"{fmt(f.get('precision'))} | {fmt(f.get('coverage'))} | "
            f"{fmt(r.get('precision'))} |"
        )
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s power=%s", args.output, power)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
