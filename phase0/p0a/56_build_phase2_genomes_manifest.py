#!/usr/bin/env python3
"""Build Phase 2 genomes_manifest.tsv from the frozen panel + downloaded files.

Validates that every panel genome has nonzero ``.fna.gz`` and ``.gff.gz`` under
the Phase 2 genome dirs, then writes a manifest compatible with
``01_extract_cds.py`` (``genome_id`` matches file stems; taxonomy from panel).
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

LOG = logging.getLogger("phase2_genomes_manifest")

MANIFEST_FIELDS = [
    "genome_id", "assembly_accession", "assembly_name", "annotation_source",
    "annotation_version", "taxid", "superkingdom", "phylum", "phylum_alias",
    "class_", "order_", "family_tax", "genus", "species", "strain",
    "gc_content", "gc_bin", "taxonomic_group", "assembly_level",
    "total_length_bp", "n_contigs", "n_cds_annotated", "n_cds_eligible",
    "download_url", "download_utc", "fasta_sha256", "gff_sha256",
    "local_fasta", "local_gff", "local_path", "notes", "phase2_role",
]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--panel", type=Path,
                   default=Path("phase0/data/phase2_panel_genomes.tsv"))
    p.add_argument("--fasta-dir", type=Path, required=True,
                   help="Dir with {genome_id}.fna.gz from fetch_phase2_panel_genomes.sh")
    p.add_argument("--gff-dir", type=Path, required=True,
                   help="Dir with {genome_id}.gff.gz")
    p.add_argument("--expected-n", type=int, default=150)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/data/phase2_genomes_manifest.tsv"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.panel.is_file():
        LOG.error("missing panel %s", args.panel)
        return 1
    rows = list(csv.DictReader(open(args.panel), delimiter="\t"))
    if len(rows) != args.expected_n:
        LOG.error("panel has %d rows; want %d", len(rows), args.expected_n)
        return 1

    out_rows = []
    missing = []
    for r in rows:
        gid = r["genome_id"]
        fa = args.fasta_dir / f"{gid}.fna.gz"
        gff = args.gff_dir / f"{gid}.gff.gz"
        if not fa.is_file() or fa.stat().st_size <= 0:
            missing.append(f"fasta:{gid}")
            continue
        if not gff.is_file() or gff.stat().st_size <= 0:
            missing.append(f"gff:{gid}")
            continue
        out_rows.append({
            "genome_id": gid,
            "assembly_accession": r.get("assembly_accession", gid),
            "assembly_name": "",
            "annotation_source": r.get("annotation_source", "RefSeq"),
            "annotation_version": "",
            "taxid": r.get("taxid", ""),
            "superkingdom": r.get("superkingdom", ""),
            "phylum": r.get("gtdb_phylum", ""),
            "phylum_alias": "",
            "class_": "",
            "order_": "",
            "family_tax": "",
            "genus": r.get("genus", ""),
            "species": r.get("species", ""),
            "strain": "",
            "gc_content": r.get("gc_content", ""),
            "gc_bin": r.get("gc_bin", ""),
            "taxonomic_group": r.get("taxonomic_group", ""),
            "assembly_level": r.get("assembly_level", ""),
            "total_length_bp": r.get("total_length_bp", ""),
            "n_contigs": r.get("n_contigs", ""),
            "n_cds_annotated": "",
            "n_cds_eligible": "",
            "download_url": r.get("ftp_path", ""),
            "download_utc": "",
            "fasta_sha256": file_sha256(fa),
            "gff_sha256": file_sha256(gff),
            "local_fasta": str(fa),
            "local_gff": str(gff),
            "local_path": str(args.fasta_dir.parent),
            "notes": "phase2_panel",
            "phase2_role": r.get("phase2_role", ""),
        })

    if missing:
        LOG.error("%d missing genome files (showing up to 20): %s",
                  len(missing), missing[:20])
        return 1
    if len(out_rows) != args.expected_n:
        LOG.error("built %d manifest rows; want %d", len(out_rows), args.expected_n)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS, delimiter="\t")
        w.writeheader()
        w.writerows(out_rows)

    prov = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "panel_sha256": file_sha256(args.panel),
        "n": len(out_rows),
        "fasta_dir": str(args.fasta_dir),
        "gff_dir": str(args.gff_dir),
        "manifest_sha256": file_sha256(args.output),
    }
    args.output.with_suffix(".provenance.json").write_text(
        json.dumps(prov, indent=2) + "\n"
    )
    LOG.info("wrote %s n=%d", args.output, len(out_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
