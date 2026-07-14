#!/usr/bin/env python3
"""Shuffled-label baseline for retrieval@10 (chance floor).

Permutes atlas labels within the evaluated atlas (seeded), then recomputes
binary hit@10 under the same identity exclusions. Context only — does not
change MoE vs BC3 win rules.

Null: after label shuffle, hit@10 should be near the chance rate implied by
label frequencies under leave_genus / hard. Absolute MoE/BC3 rates that sit
near this floor are weakly informative for biology; rates far above it still
do not imply MoE beats BC3.
"""

from __future__ import annotations

import argparse
import logging
import random
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

from lib.provenance import git_head_sha, utc_now  # noqa: E402
import importlib.util

_spec = importlib.util.spec_from_file_location("ret08", _HERE / "08_retrieval.py")
assert _spec and _spec.loader
_ret = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ret)

LOG = logging.getLogger("shuffle_baseline")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--vectors", type=Path, default=Path("phase0/cds/cds_vectors.npz"))
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_leave_genus_members.tsv"))
    p.add_argument("--split-policy", default="leave_genus")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", default="hard")
    p.add_argument("--label-field", choices=("broad", "family"), default="family")
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--view", default="BC3_aa",
                   help="Feature view for geometry (labels are shuffled; BC3 is fine).")
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--n-shuffles", type=int, default=5)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--query-chunk", type=int, default=512)
    p.add_argument("--min-family-atlas", type=int, default=5)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/shuffle_label_baseline.md"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    rows = _ret.load_rows(args.metadata)
    family_map = _ret.load_family_label_map(args.family_labels)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}
    member_ids = _ret.load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]

    if args.label_field == "broad":
        atlas_idx = [
            i for i in atlas_idx
            if rows[i].get("broad_label", "")
            and rows[i]["broad_label"] not in _ret.NON_EVAL_LABELS
        ]
    else:
        atlas_idx = [
            i for i in atlas_idx
            if _ret.label_for_row(rows[i], args.label_field, family_map)
        ]
        atlas_idx = _ret.filter_atlas_by_label_count(
            atlas_idx, rows, args.label_field, family_map, args.min_family_atlas,
        )

    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds = [rows[i]["cds_id"] for i in atlas_idx]
    true_labels = [
        _ret.label_for_row(rows[i], args.label_field, family_map) for i in atlas_idx
    ]

    split_col = _ret.SPLIT_COLUMNS[args.split_policy]
    query_idx = [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True"
        and r.get(split_col) == args.query_split
        and _ret.label_for_row(r, args.label_field, family_map)
    ]
    if args.label_field == "broad":
        query_idx = [
            i for i in query_idx
            if rows[i].get("broad_label", "") not in _ret.NON_EVAL_LABELS
        ]

    # MoEFeatures is a dataclass of arrays — must .load() from a features dir
    moe = _ret.MoEFeatures.load(args.features_dir, n_rows=len(rows), require_f2=True)
    vectors = np.load(args.vectors) if args.vectors.is_file() else None
    if args.view == "BC3_aa":
        if vectors is None:
            LOG.error("need cds_vectors.npz for BC3_aa")
            return 1
        feats = _ret.build_feature_matrix(args.view, moe, vectors)
    else:
        feats = moe.matrix(args.view)

    rng = random.Random(args.seed)
    rates: list[float] = []
    for s in range(args.n_shuffles):
        shuffled = true_labels[:]
        rng.shuffle(shuffled)
        stats, _ = _ret.evaluate_view(
            feats, rows, atlas_idx, query_idx,
            atlas_rows, atlas_cds, shuffled,
            args.label_field, family_map, args.label_field,
            args.identity, [args.topk], args.query_chunk,
        )
        key = f"retrieval_at_{args.topk}_{args.label_field}"
        rates.append(float(stats[key]))
        LOG.info("shuffle %d/%d hit@%d=%.4f n=%d",
                 s + 1, args.n_shuffles, args.topk, rates[-1], stats["n_scored"])

    mean_r = float(np.mean(rates)) if rates else float("nan")
    std_r = float(np.std(rates)) if rates else float("nan")

    lines = [
        "# Shuffled-label retrieval baseline",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        f"- view (geometry only): `{args.view}`",
        f"- label_field: `{args.label_field}`",
        f"- split: `{args.split_policy}` · identity: `{args.identity}`",
        f"- n_shuffles: {args.n_shuffles} · seed: {args.seed}",
        f"- atlas size: {len(atlas_idx)} · query pool size: {len(query_idx)}",
        "",
        f"**Mean shuffled hit@{args.topk}:** {mean_r:.4f} ± {std_r:.4f}",
        "",
        "| shuffle_i | hit@k |",
        "|----------:|------:|",
    ]
    for i, r in enumerate(rates):
        lines.append(f"| {i} | {r:.4f} |")
    lines.extend([
        "",
        "## Notes",
        "",
        "- Atlas **labels** are permuted; feature geometry is unchanged.",
        "- Use as a chance floor for absolute rates on family/broad under hard controls.",
        "- Does not modify MoE vs BC3_aa paired inference.",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    # machine-readable sidecar for 27 summary --shuffle-hit-rate
    sidecar = args.output.with_suffix(".json")
    sidecar.write_text(
        '{"mean_hit_at_k": %.6f, "std": %.6f, "n_shuffles": %d}\n'
        % (mean_r, std_r, args.n_shuffles)
    )
    print(f"wrote {args.output}")
    print(f"MEAN_SHUFFLE_HIT={mean_r:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
