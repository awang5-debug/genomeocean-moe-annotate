#!/usr/bin/env python3
"""Build a Phase 0 retrieval atlas (A1 balanced) from split assignments.

Selects eligible atlas-split CDS rows with finite MoE features (F2 by default),
writes member list + manifest per schemas/atlas_manifest.md (core columns).

Requires numpy.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import git_head_sha, utc_now, write_provenance_json  # noqa: E402

LOG = logging.getLogger("atlas_build")

SPLIT_COLUMNS = {
    "random": "split_random",
    "leave_genome": "split_leave_genome",
    "leave_genus": "split_leave_genus",
}


def load_rows(metadata_path: Path) -> list[dict[str, str]]:
    with open(metadata_path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--features", type=Path, default=Path("phase0/features/F2.npy"),
                   help="Feature matrix aligned to metadata rows (default F2).")
    p.add_argument("--atlas-id", default="A1")
    p.add_argument("--label", default="balanced")
    p.add_argument("--split-policy", choices=sorted(SPLIT_COLUMNS), default="random")
    p.add_argument("--output-dir", type=Path, default=Path("phase0/atlas"))
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    split_col = SPLIT_COLUMNS[args.split_policy]
    rows = load_rows(args.metadata)
    feats = np.load(args.features)
    if feats.shape[0] != len(rows):
        LOG.error("feature rows %d != metadata rows %d", feats.shape[0], len(rows))
        return 1

    finite = np.isfinite(feats).all(axis=1)
    member_ids: list[str] = []
    genera: set[str] = set()
    genomes: set[str] = set()
    phyla: set[str] = set()

    for i, row in enumerate(rows):
        if row.get("eligible") != "True":
            continue
        if row.get(split_col) != "atlas":
            continue
        if not finite[i]:
            continue
        member_ids.append(row["cds_id"])
        if row.get("genus"):
            genera.add(row["genus"])
        if row.get("genome_id"):
            genomes.add(row["genome_id"])
        if row.get("phylum"):
            phyla.add(row["phylum"])

    if not member_ids:
        LOG.error("no atlas members selected (check splits + %s)", args.features)
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    members_rel = f"atlas_{args.atlas_id}_{args.split_policy}_members.tsv"
    members_path = args.output_dir / members_rel
    # Legacy symlink path used by older scripts (random split only).
    legacy_path = args.output_dir / f"atlas_{args.atlas_id}_members.tsv"
    with open(members_path, "w") as f:
        for cid in member_ids:
            f.write(f"{cid}\n")
    if args.split_policy == "random":
        with open(legacy_path, "w") as f:
            for cid in member_ids:
                f.write(f"{cid}\n")

    gc_vals = []
    len_vals = []
    id_set = set(member_ids)
    for row in rows:
        if row["cds_id"] in id_set:
            try:
                gc_vals.append(float(row["gc_content"]))
                len_vals.append(int(row["nt_length"]))
            except (KeyError, ValueError):
                pass

    manifest_path = args.output_dir / "atlas_manifest.tsv"
    write_header = not manifest_path.exists() or manifest_path.stat().st_size == 0
    manifest_cols = [
        "atlas_id", "label", "split_policy", "n_members",
        "n_genomes", "n_genera", "n_phyla",
        "gc_p05", "gc_p95", "length_p05", "length_p95",
        "member_list_path", "feature_path", "build_utc", "code_commit", "seed",
    ]
    gc_arr = np.array(gc_vals, dtype=np.float64) if gc_vals else np.array([0.0])
    len_arr = np.array(len_vals, dtype=np.int64) if len_vals else np.array([0])

    row_out = {
        "atlas_id": args.atlas_id,
        "label": args.label,
        "split_policy": args.split_policy,
        "n_members": len(member_ids),
        "n_genomes": len(genomes),
        "n_genera": len(genera),
        "n_phyla": len(phyla),
        "gc_p05": float(np.percentile(gc_arr, 5)),
        "gc_p95": float(np.percentile(gc_arr, 95)),
        "length_p05": int(np.percentile(len_arr, 5)),
        "length_p95": int(np.percentile(len_arr, 95)),
        "member_list_path": members_rel,
        "feature_path": str(args.features),
        "build_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "seed": args.seed,
    }

    with open(manifest_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=manifest_cols, delimiter="\t")
        if write_header:
            w.writeheader()
        w.writerow(row_out)

    prov_path = args.output_dir / "atlas_manifest.provenance.json"
    write_provenance_json(
        prov_path,
        extraction_script="phase0/p0a/06_atlas_build.py",
        seed=args.seed,
        input_annotations=[
            {"path": str(args.metadata), "role": "cds_metadata"},
            {"path": str(args.features), "role": "features"},
        ],
        extra={
            "atlas_id": args.atlas_id,
            "split_policy": args.split_policy,
            "split_column": split_col,
            "n_members": len(member_ids),
            "members_path": str(members_path),
        },
    )

    LOG.info("atlas %s: %d members → %s", args.atlas_id, len(member_ids), members_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
