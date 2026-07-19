#!/usr/bin/env python3
"""Development-only selective annotator calibration (broad precision–coverage gate).

Fits abstention thresholds on development queries only. Family metrics are
supporting sequence-family utility and never the Pass gate.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.phase2_annotator_config import (  # noqa: E402
    DEFAULT_MIN_BITSCORE,
    DEFAULT_MIN_QUERY_COVER,
    TARGET_BROAD_COVERAGE,
    TARGET_BROAD_PRECISION,
    TOPK,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("calibrate_selective")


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


def is_gap(
    row: dict[str, str],
    *,
    topk: int,
    min_bitscore: float,
    min_cover: float,
    require_bitscore_fields: bool = True,
) -> bool:
    """Return True if this DIAMOND row is in the formal gap subset.

    If bitscore/coverage clauses are enabled (``require_bitscore_fields``),
    the relevant columns must be present; missing values raise ValueError
    instead of silently treating every row as a gap.
    """
    n_post = int(float(row.get("n_postmask_neighbors", "0") or 0))
    abstain_flag = row.get("abstain", "").lower() in {"1", "true", "yes"}
    if abstain_flag:
        return True
    if n_post < topk:
        return True

    has_bitscore = any(
        row.get(k, "") != "" for k in ("top_bitscore", "bitscore")
    )
    has_cover = any(
        row.get(k, "") != "" for k in ("query_cover", "qcov")
    )
    if require_bitscore_fields and not has_bitscore:
        raise ValueError(
            "gap rule requires top_bitscore or bitscore; column missing/empty "
            "(refusing to treat as bitscore=0)"
        )
    if require_bitscore_fields and not has_cover:
        raise ValueError(
            "gap rule requires query_cover or qcov; column missing/empty "
            "(refusing to treat as cover=0)"
        )
    if has_bitscore:
        bitscore = _f(row, "top_bitscore", _f(row, "bitscore"))
        if math.isfinite(bitscore) and bitscore < min_bitscore:
            return True
    if has_cover:
        cover = _f(row, "query_cover", _f(row, "qcov"))
        if math.isfinite(cover) and cover < min_cover:
            return True
    return False


def choose_threshold(
    scores: list[float],
    correct: list[bool],
    *,
    target_precision: float,
    target_coverage: float,
) -> dict:
    if not scores:
        return {
            "fit_status": "failed_no_data",
            "threshold": None,
            "precision": None,
            "coverage": None,
        }
    best = None
    met_prec = False
    for thr in sorted(set(scores), reverse=True):
        sel = [(c, s) for s, c in zip(scores, correct) if s >= thr]
        if not sel:
            continue
        prec = sum(1 for c, _ in sel if c) / len(sel)
        cov = len(sel) / len(scores)
        if prec + 1e-12 >= target_precision:
            met_prec = True
            if best is None or cov > best["coverage"]:
                best = {
                    "fit_status": "ok",
                    "threshold": thr,
                    "precision": prec,
                    "coverage": cov,
                }
    if not met_prec:
        return {
            "fit_status": "failed_target",
            "threshold": None,
            "precision": None,
            "coverage": 0.0,
        }
    assert best is not None
    if best["coverage"] + 1e-12 < target_coverage:
        best["fit_status"] = "failed_coverage"
    return best


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--development-predictions", type=Path, required=True,
                   help="TSV with confidence/score, true_broad_label, predicted_broad_label")
    p.add_argument("--diamond-per-query", type=Path, default=None,
                   help="Optional DIAMOND diagnostics to freeze gap rule stats")
    p.add_argument("--score-key", default="confidence_score")
    p.add_argument("--target-precision", type=float, default=TARGET_BROAD_PRECISION)
    p.add_argument("--target-coverage", type=float, default=TARGET_BROAD_COVERAGE)
    p.add_argument("--topk", type=int, default=TOPK)
    p.add_argument("--min-bitscore", type=float, default=DEFAULT_MIN_BITSCORE)
    p.add_argument("--min-query-cover", type=float, default=DEFAULT_MIN_QUERY_COVER)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/calibration/phase2_selective_calibration.json"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.development_predictions.is_file():
        LOG.error("missing %s", args.development_predictions)
        return 1
    rows = _rows(args.development_predictions)
    scores: list[float] = []
    correct: list[bool] = []
    for r in rows:
        tb = r.get("true_broad_label", "")
        pb = r.get("predicted_broad_label", "")
        if not tb or tb in NON_EVAL_LABELS or not pb:
            continue
        score = _f(r, args.score_key, _f(r, "topk_broad_purity"))
        if not math.isfinite(score):
            continue
        scores.append(score)
        correct.append(pb == tb)

    fit = choose_threshold(
        scores, correct,
        target_precision=args.target_precision,
        target_coverage=args.target_coverage,
    )

    gap_rule = {
        "topk": args.topk,
        "min_bitscore": args.min_bitscore,
        "min_query_cover": args.min_query_cover,
        "definition": (
            "gap if DIAMOND abstains OR n_postmask_neighbors < k OR "
            "bitscore/coverage below locked thresholds"
        ),
    }
    n_gap = None
    if args.diamond_per_query and args.diamond_per_query.is_file():
        drows = _rows(args.diamond_per_query)
        try:
            n_gap = sum(
                1 for r in drows
                if is_gap(
                    r, topk=args.topk, min_bitscore=args.min_bitscore,
                    min_cover=args.min_query_cover,
                )
            )
        except ValueError as exc:
            LOG.error("gap rule on DIAMOND per-query failed: %s", exc)
            return 1
        gap_rule["n_gap_development"] = n_gap
        gap_rule["diamond_per_query_sha256"] = file_sha256(args.diamond_per_query)

    payload = {
        "schema_version": "phase2.0",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "confirmatory_endpoint": "broad",
        "supporting_endpoint": "family",
        "primary_metric": "precision_coverage_broad",
        "target_precision": args.target_precision,
        "target_coverage": args.target_coverage,
        "fit": fit,
        "n_scored_development": len(scores),
        "gap_rule": gap_rule,
        "gap_rule_sha256": None,  # filled below
        "development_predictions_sha256": file_sha256(args.development_predictions),
        "notes": (
            "Thresholds locked on development only. Confirmation must apply "
            "identical gap_rule and threshold without retuning. Family is not "
            "the Pass gate."
        ),
    }
    # Stable hash of gap rule fields
    import hashlib
    gap_blob = json.dumps(gap_rule, sort_keys=True).encode()
    payload["gap_rule_sha256"] = hashlib.sha256(gap_blob).hexdigest()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    LOG.info(
        "wrote %s fit_status=%s gap_n=%s",
        args.output, fit["fit_status"], n_gap,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
