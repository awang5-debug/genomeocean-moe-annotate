#!/usr/bin/env python3
"""Attach gap_gate sidecars to a Phase 2 evaluation JSON (MoE/GO vs BC3 on gaps).

Computes genome-clustered mean Δcorrect on DIAMOND-gap queries only. Writes
``gap_gate`` under each candidate gap-arm method so ``48_phase2_decision`` can
Pass those stacks. Without this stage, MoE/GO correctly fail-close.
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
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("attach_gap_gate")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _correct(row: dict[str, str]) -> bool | None:
    tb = row.get("true_broad_label", "")
    pb = row.get("predicted_broad_label", "")
    if not tb or tb in NON_EVAL_LABELS or not pb:
        return None
    if row.get("abstain", "False") in {"True", "true", "1"}:
        return False
    return pb == tb


def genome_clustered_delta(
    candidate_rows: list[dict[str, str]],
    control_rows: list[dict[str, str]],
) -> dict:
    """Mean per-genome Δ(candidate − BC3) on shared gap queries; CI via genome means."""
    cand = {
        r.get("query_cds_id") or r.get("cds_id"): r
        for r in candidate_rows
        if (r.get("is_gap", "").lower() in {"1", "true", "yes"})
    }
    ctrl = {
        r.get("query_cds_id") or r.get("cds_id"): r
        for r in control_rows
        if (r.get("is_gap", "").lower() in {"1", "true", "yes"})
    }
    shared = sorted(set(cand) & set(ctrl))
    by_genome: dict[str, list[float]] = defaultdict(list)
    for qid in shared:
        c_ok, b_ok = _correct(cand[qid]), _correct(ctrl[qid])
        if c_ok is None or b_ok is None:
            continue
        genome = cand[qid].get("genome_id") or ctrl[qid].get("genome_id") or "unknown"
        by_genome[genome].append(float(c_ok) - float(b_ok))
    genome_means = []
    for vals in by_genome.values():
        if vals:
            genome_means.append(sum(vals) / len(vals))
    n_gap = sum(len(v) for v in by_genome.values())
    n_genomes = len(genome_means)
    if n_genomes == 0:
        return {
            "beats_bc3": False,
            "ci_lo": None,
            "ci_hi": None,
            "delta_mean": None,
            "n_gap": 0,
            "n_genomes": 0,
            "status": "incomplete",
        }
    mean = sum(genome_means) / n_genomes
    if n_genomes == 1:
        se = float("nan")
        ci_lo = ci_hi = None
    else:
        var = sum((x - mean) ** 2 for x in genome_means) / (n_genomes - 1)
        se = math.sqrt(var / n_genomes)
        # Normal approx 95% CI on genome means (honest enough for gate; not a Pass alone)
        ci_lo = mean - 1.96 * se
        ci_hi = mean + 1.96 * se
    beats = mean > 0 and (ci_lo is not None and ci_lo > 0)
    return {
        "beats_bc3": bool(beats),
        "ci_lo": None if ci_lo is None or not math.isfinite(ci_lo) else float(ci_lo),
        "ci_hi": None if ci_hi is None or not math.isfinite(ci_hi) else float(ci_hi),
        "delta_mean": float(mean),
        "n_gap": n_gap,
        "n_genomes": n_genomes,
        "status": "ok",
        "control_method": "BC3_aa",
        "metric": "genome_mean_delta_broad_correct_on_gaps",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--eval-json", type=Path, required=True,
                   help="Output of 47_evaluate_phase2_annotator.py")
    p.add_argument("--predictions", type=Path, required=True,
                   help="Same prediction TSV used for evaluation (multi-method)")
    p.add_argument(
        "--candidate-methods",
        default="DIAMOND_MoE_BC3,DIAMOND_GO_hidden,DIAMOND_BC3_GO_hidden,MoE_gap,GO_hidden",
    )
    p.add_argument("--control-method", default="BC3_aa")
    p.add_argument("--control-fallback", default="DIAMOND_BC3",
                   help="Used if control-method rows absent")
    p.add_argument("--output", type=Path, default=None,
                   help="Default: overwrite --eval-json in place")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.eval_json, args.predictions):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    eval_payload = json.loads(args.eval_json.read_text())
    rows = _rows(args.predictions)
    by_method: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_method[r.get("method", "unknown")].append(r)

    control_name = args.control_method
    control_rows = by_method.get(control_name) or by_method.get(args.control_fallback, [])
    if not control_rows:
        LOG.error(
            "no control rows for %s or %s",
            args.control_method, args.control_fallback,
        )
        return 1

    methods = eval_payload.setdefault("methods", {})
    attached = []
    for name in [x.strip() for x in args.candidate_methods.split(",") if x.strip()]:
        if name not in methods and name not in by_method:
            continue
        cand_rows = by_method.get(name, [])
        if not cand_rows:
            continue
        gate = genome_clustered_delta(cand_rows, control_rows)
        # Power floors for confirmation role
        role = eval_payload.get("role", "")
        if role == "confirmation":
            if (
                gate["n_gap"] < MIN_GAP_QUERIES_CONFIRM
                or gate["n_genomes"] < MIN_CONFIRM_GENOMES_WITH_GAP
            ):
                gate["beats_bc3"] = False
                gate["underpowered"] = True
        block = methods.setdefault(name, {})
        block["gap_gate"] = gate
        attached.append(name)
        LOG.info(
            "%s gap_gate beats_bc3=%s Δ=%.4f ci_lo=%s n_gap=%s n_genomes=%s",
            name, gate["beats_bc3"], gate.get("delta_mean") or float("nan"),
            gate.get("ci_lo"), gate["n_gap"], gate["n_genomes"],
        )

    eval_payload["gap_gate_attached_utc"] = utc_now()
    eval_payload["gap_gate_code_commit"] = git_head_sha(_HERE.parents[1])
    eval_payload["gap_gate_predictions_sha256"] = file_sha256(args.predictions)
    eval_payload["gap_gate_methods"] = attached

    out = args.output or args.eval_json
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(eval_payload, indent=2) + "\n")
    LOG.info("wrote %s attached=%s", out, attached)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
