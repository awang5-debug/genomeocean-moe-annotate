#!/usr/bin/env python3
"""Convert gap-restricted retrieval neighbor lists into Phase 2 prediction rows.

Reads --export-topk-neighbors output from 08_retrieval.py, majority-votes
neighbor labels, and emits a prediction TSV suitable for 54_attach_gap_gate.py
(is_gap=1 on every row).

--label-field broad (default): writes true_/predicted_broad_label columns.
--label-field family: writes separate family prediction columns — never overwrites
broad sealed artifacts. Prefer family-field per-query from
``08_retrieval --label-field family --min-family-atlas 5``.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("gap_neighbors_to_pred")

FAMILY_NON_EVAL = frozenset({"", "unknown", "mixed-ambiguous", "no_pfam_support"})


def majority_vote(labels: list[str]) -> tuple[str, float]:
    if not labels:
        return "", 0.0
    label, n = Counter(labels).most_common(1)[0]
    return label, n / len(labels)


def _load_family_map(path: Path | None) -> dict[str, str]:
    if path is None or not path.is_file():
        return {}
    out: dict[str, str] = {}
    with open(path) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            cid = r.get("cds_id") or ""
            if not cid:
                continue
            lab = (
                r.get("primary_family_label")
                or r.get("family_label")
                or ""
            )
            if lab:
                out[cid] = lab
    return out


def _label_for(
    cds_id: str,
    meta: dict[str, dict[str, str]],
    family_map: dict[str, str],
    label_field: str,
) -> str:
    if label_field == "family":
        return (
            family_map.get(cds_id, "")
            or meta.get(cds_id, {}).get("primary_family_label", "")
            or meta.get(cds_id, {}).get("family_label", "")
        )
    return meta.get(cds_id, {}).get("broad_label", "")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-query", type=Path, required=True,
                   help="Retrieval per-query TSV with topk_neighbor_cds_ids")
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument("--method", required=True,
                   help="Prediction method tag (e.g. MoE_gap, BC3_aa)")
    p.add_argument("--feature-view", default="",
                   help="Optional filter on feature_view column")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument(
        "--label-field",
        choices=("broad", "family"),
        default="broad",
        help="MV label space; family writes separate columns (never overwrite broad)",
    )
    p.add_argument(
        "--family-labels",
        type=Path,
        default=None,
        help="Optional cds_id,primary_family_label join (else metadata column)",
    )
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.per_query, args.metadata):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    meta = {
        r["cds_id"]: r
        for r in csv.DictReader(open(args.metadata), delimiter="\t")
        if r.get("cds_id")
    }
    family_map = _load_family_map(args.family_labels)
    skip = NON_EVAL_LABELS if args.label_field == "broad" else FAMILY_NON_EVAL

    with open(args.per_query) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        LOG.error("empty %s", args.per_query)
        return 1
    if "topk_neighbor_cds_ids" not in rows[0]:
        LOG.error("%s missing topk_neighbor_cds_ids — re-run retrieval with "
                  "--export-topk-neighbors", args.per_query)
        return 1

    out_rows: list[dict[str, str]] = []
    n_abstain = 0
    for r in rows:
        if args.feature_view and r.get("feature_view", "") != args.feature_view:
            continue
        qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
        if not qid:
            continue
        qmeta = meta.get(qid, {})
        nbr_raw = (r.get("topk_neighbor_cds_ids") or "").strip()
        nbr_ids = [x for x in nbr_raw.split(";") if x][: args.topk]
        labels = []
        for nid in nbr_ids:
            lab = _label_for(nid, meta, family_map, args.label_field)
            if lab and lab not in skip:
                labels.append(lab)
        pred, purity = majority_vote(labels)
        abstain = "1" if (len(labels) < args.topk or not pred) else "0"
        if abstain == "1":
            n_abstain += 1

        true_lab = _label_for(qid, meta, family_map, args.label_field)
        if not true_lab:
            true_lab = r.get("true_label", "") if args.label_field == "broad" else ""

        row_out: dict[str, str] = {
            "query_cds_id": qid,
            "cds_id": qid,
            "genome_id": qmeta.get("genome_id", r.get("genome_id", "")),
            "is_gap": "1",
            "abstain": abstain,
            "method": args.method,
            "feature_view": r.get("feature_view", args.feature_view),
            "label_field": args.label_field,
            "n_neighbors_labeled": str(len(labels)),
            "confidence_score": f"{purity:.6f}",
            "code_commit": git_head_sha(_HERE.parents[1]) or "",
            "generated_utc": utc_now(),
        }
        if args.label_field == "broad":
            row_out["true_broad_label"] = true_lab
            row_out["predicted_broad_label"] = pred if abstain == "0" else ""
            row_out["topk_broad_purity"] = f"{purity:.6f}"
        else:
            row_out["true_family_label"] = true_lab
            row_out["predicted_family_label"] = pred if abstain == "0" else ""
            row_out["topk_family_purity"] = f"{purity:.6f}"
            # Keep broad true for join convenience; do not invent broad preds
            row_out["true_broad_label"] = qmeta.get("broad_label", "")
            row_out["predicted_broad_label"] = ""

        out_rows.append(row_out)

    if not out_rows:
        LOG.error("no prediction rows written (feature_view filter?)")
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(out_rows[0].keys())
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(out_rows)
    LOG.info(
        "wrote %s rows=%d abstain=%d method=%s label_field=%s",
        args.output, len(out_rows), n_abstain, args.method, args.label_field,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
