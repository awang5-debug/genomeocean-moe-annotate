#!/usr/bin/env python3
"""Assign atlas / calibration / query / excluded splits for Phase 0.

Reads:
- `cds_metadata.tsv` — one row per CDS (eligible and ineligible).
- Optional identity cluster TSVs from `04_identity_clusters.py` (to populate
  `cluster_90` / `cluster_70` / `cluster_50` on the metadata table).

Writes:
- `splits_random.tsv`, `splits_leave_genome.tsv`, `splits_leave_genus.tsv`
  matching `schemas/splits.md`.
- Updated `cds_metadata.tsv` with materialized `split_*` and `cluster_*`
  columns (unless `--no_update_metadata`).
- `splits.provenance.json` summarising counts and holdout selections.

Stdlib-only. Safe to run on an LRC login or compute node.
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

from lib.provenance import file_sha256, utc_now, git_head_sha  # noqa: E402
from lib.schema_columns import CDS_METADATA_COLUMNS, format_row, header_line  # noqa: E402
from lib.split_utils import (  # noqa: E402
    CdsRecord, SplitAssignment, SplitTargets,
    assign_leave_genus, assign_leave_genome, assign_random, summarize,
)


LOG = logging.getLogger("splits")

SPLIT_COLUMNS = ("cds_id", "split", "split_reason", "split_policy", "seed", "holdout_group")


def load_records(metadata_tsv: Path) -> list[CdsRecord]:
    records: list[CdsRecord] = []
    with open(metadata_tsv) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            records.append(CdsRecord(
                cds_id=row["cds_id"],
                genome_id=row["genome_id"],
                genus=row.get("genus", "") or "",
                phylum=row.get("phylum", "") or "",
                eligible=row.get("eligible", "").strip() == "True",
                primary_family_label=row.get("primary_family_label", "") or "",
                broad_label=row.get("broad_label", "") or "",
            ))
    return records


def load_cluster_map(cluster_tsv: Path) -> dict[str, str]:
    """Return `{cds_id: cluster_id}` from an identity_clusters_XX.tsv."""
    out: dict[str, str] = {}
    with open(cluster_tsv) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            out[row["cds_id"]] = row["cluster_id"]
    return out


def write_splits_tsv(path: Path, assignments: list[SplitAssignment]) -> None:
    with open(path, "w", newline="") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(SPLIT_COLUMNS)
        for a in assignments:
            writer.writerow([
                a.cds_id, a.split, a.split_reason,
                a.split_policy, a.seed, a.holdout_group,
            ])


def update_metadata_tsv(
    metadata_tsv: Path,
    out_tsv: Path,
    *,
    random_map: dict[str, str],
    leave_genome_map: dict[str, str],
    leave_genus_map: dict[str, str],
    cluster_90: dict[str, str],
    cluster_70: dict[str, str],
    cluster_50: dict[str, str],
) -> None:
    """Rewrite metadata with split and cluster columns filled in."""
    with open(metadata_tsv) as f_in, open(out_tsv, "w", newline="") as f_out:
        reader = csv.DictReader(f_in, delimiter="\t")
        writer = csv.writer(f_out, delimiter="\t", lineterminator="\n")
        writer.writerow(CDS_METADATA_COLUMNS)
        for row in reader:
            cid = row["cds_id"]
            row["split_random"] = random_map.get(cid, "")
            row["split_leave_genome"] = leave_genome_map.get(cid, "")
            row["split_leave_genus"] = leave_genus_map.get(cid, "")
            row["cluster_90"] = cluster_90.get(cid, "")
            row["cluster_70"] = cluster_70.get(cid, "")
            row["cluster_50"] = cluster_50.get(cid, "")
            writer.writerow(format_row(row))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, required=True,
                   help="cds_metadata.tsv from 01_extract_cds.py")
    p.add_argument("--output_dir", type=Path, required=True,
                   help="Directory for splits_*.tsv (default: phase0/splits/)")
    p.add_argument("--identity_dir", type=Path,
                   help="Directory with identity_clusters_{90,70,50}.tsv "
                        "(optional; populates cluster_* columns)")
    p.add_argument("--phase", choices=("P0-A", "P0-B", "P0-C"), default="P0-A",
                   help="Split size targets (default P0-A proportional smoke).")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--n_holdout_genomes", type=int, default=4,
                   help="Genomes held out for leave_genome query split.")
    p.add_argument("--n_holdout_genera", type=int, default=4,
                   help="Genera held out for leave_genus query split.")
    p.add_argument("--atlas", type=int, default=None,
                   help="Override atlas target size (default: phase-dependent).")
    p.add_argument("--calibration", type=int, default=None,
                   help="Override calibration target size.")
    p.add_argument("--query", type=int, default=None,
                   help="Override query target size.")
    p.add_argument("--no_update_metadata", action="store_true",
                   help="Skip rewriting cds_metadata.tsv with split/cluster cols.")
    p.add_argument("--metadata_out", type=Path,
                   help="Output path for updated metadata "
                        "(default: overwrite --metadata in place via temp file).")
    p.add_argument("--log_level", default="INFO")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)

    records = load_records(args.metadata)
    n_eligible = sum(1 for r in records if r.eligible)
    LOG.info("loaded %d CDS rows (%d eligible) from %s",
             len(records), n_eligible, args.metadata)

    targets = SplitTargets.for_phase(args.phase, n_eligible)
    if args.atlas is not None:
        targets = SplitTargets(
            atlas=args.atlas,
            calibration=args.calibration or targets.calibration,
            query=args.query or targets.query,
        ).scaled_to(n_eligible)
    elif args.calibration is not None or args.query is not None:
        targets = SplitTargets(
            atlas=targets.atlas,
            calibration=args.calibration or targets.calibration,
            query=args.query or targets.query,
        ).scaled_to(n_eligible)

    LOG.info("targets (%s): atlas=%d calibration=%d query=%d (pool=%d)",
             args.phase, targets.atlas, targets.calibration, targets.query, n_eligible)

    random_assign = assign_random(records, targets, args.seed)
    genome_assign = assign_leave_genome(
        records, targets, args.seed, args.n_holdout_genomes,
    )
    genus_assign = assign_leave_genus(
        records, targets, args.seed, args.n_holdout_genera,
    )

    policies = (
        ("random", random_assign),
        ("leave_genome", genome_assign),
        ("leave_genus", genus_assign),
    )
    summaries: dict[str, dict] = {}
    for policy, assign in policies:
        out_path = args.output_dir / f"splits_{policy}.tsv"
        write_splits_tsv(out_path, assign)
        counts = summarize(assign)
        summaries[policy] = dict(counts)
        LOG.info("wrote %s  %s", out_path, counts)

    # Cluster maps (optional)
    cluster_90: dict[str, str] = {}
    cluster_70: dict[str, str] = {}
    cluster_50: dict[str, str] = {}
    if args.identity_dir:
        for pct, dest in ((90, cluster_90), (70, cluster_70), (50, cluster_50)):
            pth = args.identity_dir / f"identity_clusters_{pct}.tsv"
            if pth.exists():
                dest.update(load_cluster_map(pth))
                LOG.info("loaded %d cluster assignments from %s", len(dest), pth)
            else:
                LOG.warning("cluster file missing: %s", pth)

    if not args.no_update_metadata:
        meta_out = args.metadata_out or args.metadata
        tmp_out = meta_out.with_suffix(".tsv.tmp")
        update_metadata_tsv(
            args.metadata, tmp_out,
            random_map={a.cds_id: a.split for a in random_assign},
            leave_genome_map={a.cds_id: a.split for a in genome_assign},
            leave_genus_map={a.cds_id: a.split for a in genus_assign},
            cluster_90=cluster_90, cluster_70=cluster_70, cluster_50=cluster_50,
        )
        tmp_out.replace(meta_out)
        LOG.info("updated metadata → %s (split_* + cluster_* columns)", meta_out)

    # Holdout selections for provenance
    holdout_genomes = sorted({
        a.holdout_group for a in genome_assign
        if a.split == "query" and a.holdout_group
    })
    holdout_genera = sorted({
        a.holdout_group for a in genus_assign
        if a.split == "query" and a.holdout_group
    })

    prov = args.output_dir / "splits.provenance.json"
    doc = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(Path(__file__).resolve().parents[2]),
        "extraction_script": "phase0/p0a/05_splits.py",
        "seed": args.seed,
        "phase": args.phase,
        "targets": {
            "atlas": targets.atlas,
            "calibration": targets.calibration,
            "query": targets.query,
        },
        "n_holdout_genomes": args.n_holdout_genomes,
        "n_holdout_genera": args.n_holdout_genera,
        "holdout_genomes": holdout_genomes,
        "holdout_genera": holdout_genera,
        "input_metadata": str(args.metadata),
        "input_metadata_sha256": file_sha256(args.metadata),
        "summaries": summaries,
        "n_eligible": n_eligible,
        "n_total": len(records),
    }
    with open(prov, "w") as f:
        json.dump(doc, f, indent=2, sort_keys=False)
        f.write("\n")
    LOG.info("wrote provenance → %s", prov)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
