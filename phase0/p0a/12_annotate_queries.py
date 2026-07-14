#!/usr/bin/env python3
"""kNN atlas annotator: predict broad labels for query-split CDSs.

Retrieves top-k atlas neighbors (with identity exclusions), majority-votes
neighbor ``broad_label`` values, and writes per-query predictions. This is the
first end-to-end "annotator" step of the retrieval prototype.

Requires numpy. Reuses helpers from ``08_retrieval.py``.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import logging
import sys
from collections import Counter
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.moe_feature_store import MoEFeatures  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("annotate")


def _load_retrieval():
    path = _HERE / "08_retrieval.py"
    spec = importlib.util.spec_from_file_location("retrieval_eval", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def majority_vote(labels: list[str]) -> tuple[str, float]:
    if not labels:
        return "", 0.0
    counts = Counter(labels)
    winner, n = counts.most_common(1)[0]
    return winner, n / len(labels)


def load_calibration_threshold(path: Path) -> float:
    if not path.is_file():
        return 0.72
    import json
    data = json.loads(path.read_text())
    l2 = data.get("level_2_broad", {})
    fit = data.get("fit_status") or l2.get("fit_status", "")
    # Prefer explicit deploy_threshold; never treat a failed fit's leftover 0.5 as success.
    if "deploy_threshold" in l2 and l2["deploy_threshold"] is not None:
        return float(l2["deploy_threshold"])
    chosen = l2.get("chosen_threshold")
    if chosen is None or fit in {"failed_target", "failed_coverage", "failed_no_data"}:
        return 0.72
    return float(chosen)


def routing_entropy_penalty(f10_row: np.ndarray) -> float:
    if f10_row.shape[0] < 2 or not np.isfinite(f10_row[1]):
        return 0.0
    # High entropy → lower confidence (penalty up to 0.2)
    ent = float(f10_row[1])
    return min(0.2, max(0.0, (ent - 1.5) * 0.1))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--f2", type=Path, default=Path("phase0/features/F2.npy"))
    p.add_argument("--f1", type=Path, default=Path("phase0/features/F1.npy"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_members.tsv"))
    p.add_argument("--feature-view", default="F7",
                   help="MoE view (F1–F7) or fuse:F2,F5. Default F7 falls back to F2 if missing.")
    p.add_argument("--split-policy", choices=("random", "leave_genome", "leave_genus"),
                   default="random")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", default="medium")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--annotator-version", choices=("1", "2"), default="1")
    p.add_argument("--calibration", type=Path,
                   default=Path("phase0/calibration/calibration.json"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"),
                   help="Prefer HMMER labels; fall back to GFF family_labels.tsv if missing.")
    p.add_argument("--f10", type=Path, default=Path("phase0/features/F10.npy"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/annotations/query_broad_predictions.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    rev = _load_retrieval()

    if not args.family_labels.is_file():
        fallback = Path("phase0/labels/family_labels.tsv")
        if fallback.is_file():
            LOG.warning("family labels %s missing — falling back to %s",
                        args.family_labels, fallback)
            args.family_labels = fallback
        else:
            LOG.warning("no family label TSV found; family predictions will be empty")

    split_col = rev.SPLIT_COLUMNS[args.split_policy]
    rows = rev.load_rows(args.metadata)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}

    member_ids = rev.load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    atlas_idx = [
        i for i in atlas_idx
        if rows[i].get("broad_label", "")
        and rows[i]["broad_label"] not in NON_EVAL_LABELS
    ]

    f2 = np.load(args.f2)
    vectors = np.load(args.vectors)
    moe = MoEFeatures.load(args.features_dir, n_rows=len(rows))
    moe.f2 = f2
    if not args.atlas_members.is_file():
        LOG.error("missing atlas members: %s", args.atlas_members)
        return 1

    query_idx: list[int] = []
    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get(split_col) != args.query_split:
            continue
        if not np.isfinite(f2[i]).all():
            continue
        query_idx.append(i)

    if not atlas_idx or not query_idx:
        LOG.error("empty atlas (%d) or queries (%d)", len(atlas_idx), len(query_idx))
        return 1

    allowed = rev.available_views(moe, include_baselines=False)
    feature_view_req = args.feature_view
    if feature_view_req == "F7" and "F7" not in allowed:
        LOG.warning("F7 not available — falling back to F2 for MoE annotator")
        feature_view_req = "F2"

    fuse = feature_view_req.startswith("fuse:")
    if fuse:
        view_names = [v.strip() for v in feature_view_req[5:].split(",") if v.strip()]
        if not view_names:
            LOG.error("empty fuse view list in %r", feature_view_req)
            return 1
        for v in view_names:
            if v not in allowed:
                LOG.error("unknown or unavailable fuse view %s (available: %s)",
                          v, ", ".join(sorted(allowed)))
                return 1
        fuse_label = "HYBRID_" + "_".join(view_names)
        sim_all, atlas_idx, query_idx = rev.fused_similarity_matrix(
            view_names, moe, vectors, atlas_idx, query_idx,
        )
        if sim_all.size == 0 or not atlas_idx or not query_idx:
            LOG.error("fused similarity empty after finite-row intersection")
            return 1
        feature_view = fuse_label
    else:
        feature_view = feature_view_req
        if feature_view not in allowed:
            LOG.error("unknown or unavailable view %s (available: %s)",
                      feature_view, ", ".join(sorted(allowed)))
            return 1
        feats = rev.build_feature_matrix(feature_view, moe, vectors)
        if feature_view in rev.MOE_VIEWS:
            atlas_idx = rev.finite_indices(feats, atlas_idx)
            query_idx = rev.finite_indices(feats, query_idx)
        if not atlas_idx or not query_idx:
            LOG.error("empty atlas (%d) or queries (%d) for view %s",
                      len(atlas_idx), len(query_idx), feature_view)
            return 1
        a_mat = feats[atlas_idx]
        q_mat = feats[query_idx]
        a_std, q_std = rev.standardize_fit_transform(a_mat, q_mat)
        sim_all = rev.l2_normalize(q_std) @ rev.l2_normalize(a_std).T

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds_ids = [r["cds_id"] for r in atlas_rows]
    atlas_broad = [r["broad_label"] for r in atlas_rows]
    family_map = rev.load_family_label_map(args.family_labels)
    atlas_family = [
        rev.label_for_row(r, "family", family_map) for r in atlas_rows
    ]

    f10 = None
    if args.annotator_version == "2" and args.f10.is_file():
        f10 = np.load(args.f10)
    purity_threshold = load_calibration_threshold(args.calibration)

    LOG.info("annotate view=%s v%s atlas=%d queries=%d topk=%d identity=%s",
             feature_view, args.annotator_version, len(atlas_idx), len(query_idx),
             args.topk, args.identity)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_cols_v1 = [
        "cds_id", "true_broad_label", "predicted_broad_label", "vote_fraction",
        "vote_broad_label", "vote_family_label",
        "n_neighbors", "top_neighbor_ids", "feature_view", "identity_setting",
        "topk", "split_policy", "query_split", "computed_utc", "code_commit",
    ]
    out_cols_v2 = out_cols_v1 + [
        "true_family_label", "predicted_family_label", "topk_broad_purity",
        "topk_family_purity", "confidence_score", "abstain", "abstain_reason",
        "n_cross_genus_neighbors",
    ]
    out_cols = out_cols_v2 if args.annotator_version == "2" else out_cols_v1
    now = utc_now()
    commit = git_head_sha(_HERE.parents[1]) or ""
    n_correct = 0
    n_labeled = 0
    n_written = 0

    with open(args.output, "w", newline="") as fout:
        w = csv.DictWriter(fout, fieldnames=out_cols, delimiter="\t")
        w.writeheader()
        for qi, q_row_idx in enumerate(query_idx):
            q_row = rows[q_row_idx]
            excluded = rev.atlas_exclusion_mask(
                args.identity, q_row, atlas_rows, atlas_cds_ids,
            )
            top_idx, nn = rev.topk_neighbor_indices(
                sim_all[qi], excluded, args.topk,
            )
            if nn == 0:
                continue
            neighbor_labels = [atlas_broad[j] for j in top_idx]
            neighbor_families = [atlas_family[j] for j in top_idx]
            neighbor_ids = [atlas_cds_ids[j] for j in top_idx]
            pred, frac = majority_vote(neighbor_labels)
            pred_fam, frac_fam = majority_vote(
                [f for f in neighbor_families if f],
            )
            true_lbl = q_row.get("broad_label", "")
            true_fam = rev.label_for_row(q_row, "family", family_map)
            n_cross_genus = sum(
                1 for j in top_idx
                if atlas_rows[j].get("genus", "") != q_row.get("genus", "")
            )
            row = {
                "cds_id": q_row["cds_id"],
                "true_broad_label": true_lbl,
                "predicted_broad_label": pred,
                "vote_fraction": f"{frac:.4f}",
                "vote_broad_label": pred,
                "vote_family_label": pred_fam,
                "n_neighbors": nn,
                "top_neighbor_ids": "|".join(neighbor_ids),
                "feature_view": feature_view,
                "identity_setting": args.identity,
                "topk": args.topk,
                "split_policy": args.split_policy,
                "query_split": args.query_split,
                "computed_utc": now,
                "code_commit": commit,
            }
            if args.annotator_version == "2":
                ent_pen = 0.0
                if f10 is not None and q_row_idx < f10.shape[0]:
                    ent_pen = routing_entropy_penalty(f10[q_row_idx])
                conf = max(0.0, min(1.0, frac - ent_pen))
                abstain = conf < purity_threshold or frac < purity_threshold
                reason = ""
                if abstain:
                    reason = "low_topk_purity" if frac < purity_threshold else "high_routing_entropy"
                row.update({
                    "true_family_label": true_fam,
                    "predicted_family_label": "" if abstain else pred_fam,
                    "topk_broad_purity": f"{frac:.4f}",
                    "topk_family_purity": f"{frac_fam:.4f}",
                    "confidence_score": f"{conf:.4f}",
                    "abstain": "True" if abstain else "False",
                    "abstain_reason": reason,
                    "n_cross_genus_neighbors": str(n_cross_genus),
                })
                if abstain:
                    row["predicted_broad_label"] = ""
            if true_lbl and true_lbl not in NON_EVAL_LABELS and not (
                args.annotator_version == "2" and row.get("abstain") == "True"
            ):
                n_labeled += 1
                if pred == true_lbl:
                    n_correct += 1
            w.writerow(row)
            n_written += 1

    if n_written == 0:
        LOG.error("no predictions written")
        return 1

    acc = n_correct / n_labeled if n_labeled else float("nan")
    LOG.info("wrote %s (%d predictions, broad accuracy %.4f on %d labeled queries)",
             args.output, n_written, acc, n_labeled)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
