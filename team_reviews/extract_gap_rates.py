#!/usr/bin/env python3
"""Extract gap-gene stats from LRC predictions → team_reviews/poster_data.json.

Compatible with Python 3.6+ (LRC login nodes).
"""

import argparse
import csv
import json
import os

NON_EVAL = {"", "unknown", "mixed-ambiguous", "no_pfam_support"}


def _correct(row):
    tb = row.get("true_broad_label", "")
    pb = row.get("predicted_broad_label", "")
    if not tb or tb in NON_EVAL or not pb:
        return None
    if row.get("abstain", "").lower() in {"true", "1"}:
        return False
    return pb == tb


def _load_gap_correct(path, method):
    out = {}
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


def gap_disagreement(path):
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


def _role_key(predictions_path, role_arg):
    if role_arg:
        return role_arg
    if "gap_confirm" in predictions_path.replace("\\", "/"):
        return "gap_confirm"
    return "gap_dev"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--predictions",
        default="phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_predictions.tsv",
    )
    p.add_argument(
        "--eval-json",
        default="phase0/retrieval_phase2/gap_dev/gap_moe_vs_bc3_eval.json",
    )
    p.add_argument(
        "--out",
        default="team_reviews/poster_data.json",
    )
    p.add_argument(
        "--role",
        default="",
        help="JSON key: gap_dev or gap_confirm (auto-detected from path if omitted)",
    )
    args = p.parse_args()

    moe_map, _ = _load_gap_correct(args.predictions, "MoE_gap")
    comp_map, _ = _load_gap_correct(args.predictions, "BC3_aa")
    n_moe = len(moe_map)
    n_comp = len(comp_map)
    moe_rate = sum(moe_map.values()) / float(n_moe) if n_moe else float("nan")
    comp_rate = sum(comp_map.values()) / float(n_comp) if n_comp else float("nan")
    disagree = gap_disagreement(args.predictions)

    gate = {}
    if os.path.isfile(args.eval_json):
        with open(args.eval_json) as f:
            ev = json.load(f)
        gate = (ev.get("methods") or {}).get("MoE_gap", {}).get("gap_gate") or {}

    role = _role_key(args.predictions, args.role)
    payload = {
        role: {
            "moe_correct_fraction": moe_rate,
            "comp_correct_fraction": comp_rate,
            "n_gap_moe": n_moe,
            "n_gap_comp": n_comp,
            "disagreement": disagree,
            "genome_mean_delta": gate.get("delta_mean"),
            "ci_lo": gate.get("ci_lo"),
            "ci_hi": gate.get("ci_hi"),
            "source_predictions": args.predictions,
            "source_eval": args.eval_json,
        }
    }
    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    print("wrote {}".format(args.out))
    print("  role key: {}".format(role))
    print("  MoE gap correct: {:.4f} (n={})".format(moe_rate, n_moe))
    print("  Comp gap correct: {:.4f} (n={})".format(comp_rate, n_comp))
    print("  disagreement: {}".format(disagree))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
