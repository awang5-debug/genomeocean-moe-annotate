#!/usr/bin/env python3
"""Select the P0-A MoE feature smoke subset (Plan §28 action #5).

Picks deterministically:
- 100 eligible CDSs (default 5 per genome × 20 genomes)
- 20 non-CDS features: 1 tRNA or rRNA per genome from GFF3

Writes `phase0/data/smoke_subset.tsv` used by the MoE routing extractor to
limit GPU work to these 120 entities.

Stdlib-only.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.gff_io import GffFeature, iter_gff  # noqa: E402
from lib.provenance import file_sha256, utc_now, git_head_sha  # noqa: E402


LOG = logging.getLogger("smoke_subset")

SUBSET_COLUMNS = (
    "entity_id", "entity_type", "genome_id", "contig_id",
    "start", "end", "strand", "gff_feature_type",
)


def load_eligible_cds(metadata_tsv: Path) -> dict[str, list[dict]]:
    """Return {genome_id: [row dicts]} for eligible CDSs."""
    by_genome: dict[str, list[dict]] = defaultdict(list)
    with open(metadata_tsv) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            if row.get("eligible", "").strip() != "True":
                continue
            by_genome[row["genome_id"]].append(row)
    return dict(by_genome)


def pick_cds(
    by_genome: dict[str, list[dict]], n_per_genome: int, seed: int,
) -> list[dict]:
    rng = random.Random(seed)
    picked: list[dict] = []
    for gid in sorted(by_genome):
        pool = sorted(by_genome[gid], key=lambda r: r["cds_id"])
        rng.shuffle(pool)
        picked.extend(pool[:n_per_genome])
    return picked


def scan_rna_features(gff_dir: Path) -> dict[str, list[dict]]:
    """Return {genome_stem: [RNA feature rows]} from GFF3."""
    by_genome: dict[str, list[dict]] = defaultdict(list)
    for gff_path in sorted(gff_dir.glob("*.gff")):
        genome_id = gff_path.stem
        idx = 0
        for feat in iter_gff(gff_path):
            if isinstance(feat, str):
                continue
            if feat.type not in ("tRNA", "rRNA"):
                continue
            entity_id = (
                f"{genome_id}|{feat.seqid}|{feat.start}|{feat.end}|"
                f"{feat.strand}|{feat.type.lower()}|{idx}"
            )
            by_genome[genome_id].append({
                "entity_id": entity_id,
                "entity_type": feat.type.lower(),
                "genome_id": genome_id,
                "contig_id": feat.seqid,
                "start": str(feat.start),
                "end": str(feat.end),
                "strand": feat.strand,
                "gff_feature_type": feat.type,
            })
            idx += 1
    return dict(by_genome)


def pick_rna(
    by_genome: dict[str, list[dict]], n_per_genome: int, seed: int,
) -> list[dict]:
    rng = random.Random(seed + 1)
    picked: list[dict] = []
    for gid in sorted(by_genome):
        pool = by_genome[gid]
        if not pool:
            LOG.warning("no tRNA/rRNA in %s — skipping RNA pick", gid)
            continue
        rng.shuffle(pool)
        picked.extend(pool[:n_per_genome])
    return picked


def write_subset(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUBSET_COLUMNS, delimiter="\t")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: row.get(c, "") for c in SUBSET_COLUMNS})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument("--gff_dir", type=Path, required=True)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/data/smoke_subset.tsv"))
    p.add_argument("--n_cds_per_genome", type=int, default=5,
                   help="CDSs per genome (default 5 × 20 = 100).")
    p.add_argument("--n_rna_per_genome", type=int, default=1,
                   help="tRNA/rRNA per genome (default 1 × 20 = 20).")
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    by_cds = load_eligible_cds(args.metadata)
    cds_rows = pick_cds(by_cds, args.n_cds_per_genome, args.seed)
    cds_out = [{
        "entity_id": r["cds_id"],
        "entity_type": "cds",
        "genome_id": r["genome_id"],
        "contig_id": r["contig_id"],
        "start": r["start"],
        "end": r["end"],
        "strand": r["strand"],
        "gff_feature_type": "CDS",
    } for r in cds_rows]

    rna_by_genome = scan_rna_features(args.gff_dir)
    rna_rows = pick_rna(rna_by_genome, args.n_rna_per_genome, args.seed)

    all_rows = cds_out + rna_rows
    write_subset(args.output, all_rows)
    LOG.info("wrote %d entities (%d CDS + %d RNA) → %s",
             len(all_rows), len(cds_out), len(rna_rows), args.output)

    prov = args.output.with_suffix(".provenance.json")
    with open(prov, "w") as f:
        json.dump({
            "generated_utc": utc_now(),
            "code_commit": git_head_sha(Path(__file__).resolve().parents[2]),
            "script": "phase0/p0a/07_select_smoke_subset.py",
            "seed": args.seed,
            "n_cds": len(cds_out),
            "n_rna": len(rna_rows),
            "n_cds_per_genome": args.n_cds_per_genome,
            "n_rna_per_genome": args.n_rna_per_genome,
            "input_metadata": str(args.metadata),
            "input_metadata_sha256": file_sha256(args.metadata),
        }, f, indent=2)
        f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
