#!/usr/bin/env python3
"""Stamp locked calibration onto prediction rows and apply the score threshold.

Writes calibration_sha256 + threshold_applied on every row. Rows with score
below the locked threshold (or missing score / empty prediction) are marked
abstain=1. Does not retune the threshold.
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

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("bind_selective")


def _f(row: dict[str, str], key: str, default: float = float("nan")) -> float:
    raw = row.get(key, "")
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--predictions", type=Path, required=True)
    p.add_argument("--calibration", type=Path, required=True)
    p.add_argument("--score-key", default="confidence_score")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.predictions, args.calibration):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    cal = json.loads(args.calibration.read_text())
    thr = (cal.get("fit") or {}).get("threshold")
    cal_sha = file_sha256(args.calibration)
    thr_str = f"{float(thr):.6f}" if thr is not None else ""

    with open(args.predictions) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        LOG.error("empty predictions %s", args.predictions)
        return 1

    n_force_abstain = 0
    out_rows: list[dict[str, str]] = []
    for r in rows:
        row = dict(r)
        score = _f(row, args.score_key, _f(row, "topk_broad_purity"))
        already = row.get("abstain", "").lower() in {"1", "true", "yes"}
        pred = row.get("predicted_broad_label", "")
        below = thr is not None and (not math.isfinite(score) or score < float(thr))
        if already or not pred or below:
            if not already and (not pred or below):
                n_force_abstain += 1
            row["abstain"] = "1"
        else:
            row["abstain"] = row.get("abstain") or "0"
        row["calibration_sha256"] = cal_sha
        row["threshold_applied"] = thr_str
        out_rows.append(row)

    fields = list(out_rows[0].keys())
    for extra in ("calibration_sha256", "threshold_applied"):
        if extra not in fields:
            fields.append(extra)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out_rows)

    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "calibration_sha256": cal_sha,
        "threshold_applied": thr_str if thr is not None else None,
        "fit_status": (cal.get("fit") or {}).get("fit_status"),
        "n_rows": len(out_rows),
        "n_force_abstain_by_threshold": n_force_abstain,
        "predictions_in_sha256": file_sha256(args.predictions),
        "predictions_out_sha256": file_sha256(args.output),
    }
    args.output.with_suffix(".provenance.json").write_text(
        json.dumps(side, indent=2) + "\n"
    )
    LOG.info(
        "wrote %s rows=%d force_abstain=%d thr=%s",
        args.output, len(out_rows), n_force_abstain, thr_str or "none",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
