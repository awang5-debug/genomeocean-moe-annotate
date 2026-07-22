#!/usr/bin/env python3
"""Stitch literal DIAMOND_BC3 stack predictions (Workstream B).

Policy (prereg / tipped product path):
  - Where selective DIAMOND fires (abstain=0 and predicted label present): keep DIAMOND call.
  - Where DIAMOND abstains / is a formal gap: fill with BC3_aa gap prediction when available.
  - Otherwise abstain.

Emits one combined TSV with method tags ``DIAMOND`` (DIAMOND_only baseline) and
``DIAMOND_BC3`` (stack). Does not retune calibration — copies SHA/threshold from
bound DIAMOND rows onto every output row.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("stitch_diamond_bc3")

REQUIRED_DIAMOND = (
    "query_cds_id", "predicted_broad_label", "true_broad_label", "abstain", "method",
)


def _truthy(raw: str) -> bool:
    return str(raw).strip().lower() in {"1", "true", "yes"}


def _qid(row: dict[str, str]) -> str:
    return (row.get("query_cds_id") or row.get("cds_id") or "").strip()


def _load_tsv(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _index_by_qid(rows: list[dict[str, str]], *, method: str | None = None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        if method is not None:
            m = (r.get("method") or "").strip()
            if m and m != method:
                continue
        qid = _qid(r)
        if qid:
            out[qid] = r
    return out


def stitch(
    diamond_rows: list[dict[str, str]],
    bc3_rows: list[dict[str, str]],
    *,
    bc3_method: str = "BC3_aa",
) -> tuple[list[dict[str, str]], dict]:
    diamond = _index_by_qid(diamond_rows)
    bc3 = _index_by_qid(bc3_rows, method=bc3_method)
    # Also accept rows without method tag
    if not bc3:
        bc3 = _index_by_qid(bc3_rows, method=None)

    stats = {
        "n_diamond_queries": len(diamond),
        "n_bc3_rows": len(bc3),
        "n_stack_diamond_call": 0,
        "n_stack_bc3_fill": 0,
        "n_stack_abstain": 0,
        "n_gap_missing_bc3": 0,
    }
    out: list[dict[str, str]] = []

    for qid, d in sorted(diamond.items()):
        cal = d.get("calibration_sha256", "")
        thr = d.get("threshold_applied", "")
        diamond_abstain = _truthy(d.get("abstain", ""))
        diamond_gap = _truthy(d.get("is_gap", ""))
        diamond_pred = (d.get("predicted_broad_label") or "").strip()
        diamond_fires = (not diamond_abstain) and bool(diamond_pred)

        # --- DIAMOND_only baseline row ---
        only = dict(d)
        only["method"] = "DIAMOND"
        only["query_cds_id"] = qid
        only["cds_id"] = qid
        only["stack_source"] = "diamond"
        only["calibration_sha256"] = cal
        only["threshold_applied"] = thr
        out.append(only)

        # --- DIAMOND_BC3 stack row ---
        stack = dict(d)
        stack["method"] = "DIAMOND_BC3"
        stack["query_cds_id"] = qid
        stack["cds_id"] = qid
        stack["calibration_sha256"] = cal
        stack["threshold_applied"] = thr

        if diamond_fires:
            stack["predicted_broad_label"] = diamond_pred
            stack["abstain"] = "0"
            stack["stack_source"] = "diamond"
            stats["n_stack_diamond_call"] += 1
        else:
            b = bc3.get(qid)
            b_pred = (b.get("predicted_broad_label") or "").strip() if b else ""
            b_abstain = _truthy(b.get("abstain", "")) if b else True
            if b and b_pred and not b_abstain:
                stack["predicted_broad_label"] = b_pred
                stack["abstain"] = "0"
                stack["confidence_score"] = b.get("confidence_score") or b.get(
                    "topk_broad_purity", stack.get("confidence_score", "")
                )
                stack["stack_source"] = "bc3_gap"
                # Keep diamond is_gap flag for power floors; stack still covers gaps.
                if not stack.get("is_gap"):
                    stack["is_gap"] = "1" if diamond_gap or diamond_abstain else stack.get("is_gap", "0")
                stats["n_stack_bc3_fill"] += 1
            else:
                stack["predicted_broad_label"] = ""
                stack["abstain"] = "1"
                stack["stack_source"] = "abstain"
                stats["n_stack_abstain"] += 1
                if diamond_gap or diamond_abstain:
                    stats["n_gap_missing_bc3"] += 1

        out.append(stack)

    stats["n_output_rows"] = len(out)
    return out, stats


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--diamond-predictions",
        type=Path,
        required=True,
        help="Bound confirmation DIAMOND predictions (calibration_sha256 required)",
    )
    p.add_argument(
        "--bc3-gap-predictions",
        type=Path,
        required=True,
        help="BC3_aa predictions on formal gaps (e.g. gap_confirm/BC3_aa_predictions.tsv)",
    )
    p.add_argument("--bc3-method", default="BC3_aa")
    p.add_argument(
        "--output",
        type=Path,
        default=Path("phase0/diamond_phase2/confirm/diamond_bc3_stack_predictions.tsv"),
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.diamond_predictions, args.bc3_gap_predictions):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    diamond_rows = _load_tsv(args.diamond_predictions)
    bc3_rows = _load_tsv(args.bc3_gap_predictions)
    if not diamond_rows:
        LOG.error("empty diamond predictions")
        return 1
    for col in REQUIRED_DIAMOND:
        if col not in diamond_rows[0]:
            LOG.error("diamond predictions missing column %s", col)
            return 1
    if not any(r.get("calibration_sha256") for r in diamond_rows):
        LOG.error("diamond predictions unbound — run 58_bind_selective_calibration first")
        return 1

    out_rows, stats = stitch(diamond_rows, bc3_rows, bc3_method=args.bc3_method)
    # Stable field order: union preserving diamond order then extras
    fields: list[str] = []
    for r in out_rows:
        for k in r:
            if k not in fields:
                fields.append(k)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out_rows)

    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "diamond_predictions_sha256": file_sha256(args.diamond_predictions),
        "bc3_gap_predictions_sha256": file_sha256(args.bc3_gap_predictions),
        "output_sha256": file_sha256(args.output),
        "bc3_method": args.bc3_method,
        "policy": (
            "DIAMOND selective call when abstain=0; else BC3_aa on gap; else abstain"
        ),
        "stats": stats,
        "claim_boundary": (
            "Workstream B packaging only. Does not reopen MoE-on-gaps. "
            "Family supporting metrics remain optional."
        ),
    }
    args.output.with_suffix(".provenance.json").write_text(
        json.dumps(side, indent=2, sort_keys=True) + "\n"
    )
    LOG.info(
        "wrote %s rows=%d diamond_call=%d bc3_fill=%d abstain=%d",
        args.output,
        stats["n_output_rows"],
        stats["n_stack_diamond_call"],
        stats["n_stack_bc3_fill"],
        stats["n_stack_abstain"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
