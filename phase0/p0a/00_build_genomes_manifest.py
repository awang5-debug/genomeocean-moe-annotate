#!/usr/bin/env python3
"""Build `genomes_manifest.tsv` for the P0-A 20-genome set.

Combines hand-curated NCBI taxonomy for these 20 model organisms with:
- GFF pragmas (`##species`, `#!genome-build-accession`, `#!genome-build`) for
  taxid and assembly accession + name.
- FASTA statistics (n_contigs, total_length_bp, gc_content) computed from the
  local files.

Output is one TSV row per genome, ordered by `genome_id`, matching
`schemas/genomes_manifest.md`.

Stdlib-only.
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

from lib.fasta_io import iter_fasta  # noqa: E402
from lib.gff_io import iter_gff, parse_pragmas  # noqa: E402
from lib.provenance import file_sha256, write_provenance_json  # noqa: E402


LOG = logging.getLogger("build_manifest")


# ---------------------------------------------------------------------------
# Hand-curated taxonomy for the 20-genome P0-A set (NCBI Taxonomy lineages).
# The genome_id key matches the FASTA/GFF filename stem in
# phase0/genomes/{fasta,gff3}/.
#
# Fields per entry mirror the taxonomy columns in `schemas/genomes_manifest.md`:
#   superkingdom, phylum, class_, order_, family_tax, genus, species, strain,
#   phylum_alias (optional), taxonomic_group (§5.2 bucket).
#
# Phylum names follow current NCBI (2024+): Firmicutes → Bacillota, etc.
# The prior name (if any) is recorded in `phylum_alias` so downstream code
# that groups by the older §5.2 wording still works.
# ---------------------------------------------------------------------------

TAXONOMY: dict[str, dict[str, str]] = {
    "bburgdorferi_b31": {
        "superkingdom": "Bacteria", "phylum": "Spirochaetota",
        "phylum_alias": "Spirochaetes",
        "class_": "Spirochaetia", "order_": "Spirochaetales",
        "family_tax": "Borreliaceae", "genus": "Borreliella",
        "species": "Borreliella burgdorferi", "strain": "B31",
        "taxonomic_group": "Spirochaetota_or_AT_rich",
    },
    "bsubtilis_168": {
        "superkingdom": "Bacteria", "phylum": "Bacillota",
        "phylum_alias": "Firmicutes",
        "class_": "Bacilli", "order_": "Bacillales",
        "family_tax": "Bacillaceae", "genus": "Bacillus",
        "species": "Bacillus subtilis", "strain": "168",
        "taxonomic_group": "Firmicutes",
    },
    "bthetaiotaomicron_5482": {
        "superkingdom": "Bacteria", "phylum": "Bacteroidota",
        "phylum_alias": "Bacteroidetes",
        "class_": "Bacteroidia", "order_": "Bacteroidales",
        "family_tax": "Bacteroidaceae", "genus": "Bacteroides",
        "species": "Bacteroides thetaiotaomicron", "strain": "VPI-5482",
        "taxonomic_group": "Bacteroidota",
    },
    "ccrescentus_na1000": {
        "superkingdom": "Bacteria", "phylum": "Pseudomonadota",
        "phylum_alias": "Proteobacteria",
        "class_": "Alphaproteobacteria", "order_": "Caulobacterales",
        "family_tax": "Caulobacteraceae", "genus": "Caulobacter",
        "species": "Caulobacter vibrioides", "strain": "NA1000",
        "taxonomic_group": "Proteobacteria",
    },
    "cdifficile_630": {
        "superkingdom": "Bacteria", "phylum": "Bacillota",
        "phylum_alias": "Firmicutes",
        "class_": "Clostridia", "order_": "Peptostreptococcales",
        "family_tax": "Peptostreptococcaceae", "genus": "Clostridioides",
        "species": "Clostridioides difficile", "strain": "630",
        "taxonomic_group": "Firmicutes",
    },
    "cglutamicum_13032": {
        "superkingdom": "Bacteria", "phylum": "Actinomycetota",
        "phylum_alias": "Actinobacteria",
        "class_": "Actinomycetes", "order_": "Mycobacteriales",
        "family_tax": "Corynebacteriaceae", "genus": "Corynebacterium",
        "species": "Corynebacterium glutamicum", "strain": "ATCC 13032",
        "taxonomic_group": "Actinobacteria",
    },
    "dradiodurans_r1": {
        "superkingdom": "Bacteria", "phylum": "Deinococcota",
        "phylum_alias": "Deinococcus-Thermus",
        "class_": "Deinococci", "order_": "Deinococcales",
        "family_tax": "Deinococcaceae", "genus": "Deinococcus",
        "species": "Deinococcus radiodurans", "strain": "R1",
        "taxonomic_group": "Other_bacteria",
    },
    "ecoli_k12": {
        "superkingdom": "Bacteria", "phylum": "Pseudomonadota",
        "phylum_alias": "Proteobacteria",
        "class_": "Gammaproteobacteria", "order_": "Enterobacterales",
        "family_tax": "Enterobacteriaceae", "genus": "Escherichia",
        "species": "Escherichia coli", "strain": "K-12 substr. MG1655",
        "taxonomic_group": "Proteobacteria",
    },
    "hpylori_26695": {
        "superkingdom": "Bacteria", "phylum": "Campylobacterota",
        "phylum_alias": "Epsilonproteobacteria",
        "class_": "Epsilonproteobacteria", "order_": "Campylobacterales",
        "family_tax": "Helicobacteraceae", "genus": "Helicobacter",
        "species": "Helicobacter pylori", "strain": "26695",
        "taxonomic_group": "Proteobacteria",
    },
    "hsalinarum_nrc1": {
        "superkingdom": "Archaea", "phylum": "Euryarchaeota",
        "phylum_alias": "",
        "class_": "Halobacteria", "order_": "Halobacteriales",
        "family_tax": "Halobacteriaceae", "genus": "Halobacterium",
        "species": "Halobacterium salinarum", "strain": "NRC-1",
        "taxonomic_group": "Archaea",
    },
    "lplantarum_wcfs1": {
        "superkingdom": "Bacteria", "phylum": "Bacillota",
        "phylum_alias": "Firmicutes",
        "class_": "Bacilli", "order_": "Lactobacillales",
        "family_tax": "Lactobacillaceae", "genus": "Lactiplantibacillus",
        "species": "Lactiplantibacillus plantarum", "strain": "WCFS1",
        "taxonomic_group": "Firmicutes",
    },
    "mjannaschii_dsm2661": {
        "superkingdom": "Archaea", "phylum": "Methanobacteriota",
        "phylum_alias": "Euryarchaeota",
        "class_": "Methanococci", "order_": "Methanococcales",
        "family_tax": "Methanocaldococcaceae", "genus": "Methanocaldococcus",
        "species": "Methanocaldococcus jannaschii", "strain": "DSM 2661",
        "taxonomic_group": "Archaea",
    },
    "mtb_h37rv": {
        "superkingdom": "Bacteria", "phylum": "Actinomycetota",
        "phylum_alias": "Actinobacteria",
        "class_": "Actinomycetes", "order_": "Mycobacteriales",
        "family_tax": "Mycobacteriaceae", "genus": "Mycobacterium",
        "species": "Mycobacterium tuberculosis", "strain": "H37Rv",
        "taxonomic_group": "Actinobacteria",
    },
    "paeruginosa_pao1": {
        "superkingdom": "Bacteria", "phylum": "Pseudomonadota",
        "phylum_alias": "Proteobacteria",
        "class_": "Gammaproteobacteria", "order_": "Pseudomonadales",
        "family_tax": "Pseudomonadaceae", "genus": "Pseudomonas",
        "species": "Pseudomonas aeruginosa", "strain": "PAO1",
        "taxonomic_group": "Proteobacteria",
    },
    "saureus_nctc8325": {
        "superkingdom": "Bacteria", "phylum": "Bacillota",
        "phylum_alias": "Firmicutes",
        "class_": "Bacilli", "order_": "Bacillales",
        "family_tax": "Staphylococcaceae", "genus": "Staphylococcus",
        "species": "Staphylococcus aureus", "strain": "NCTC 8325",
        "taxonomic_group": "Firmicutes",
    },
    "scoelicolor_a32": {
        "superkingdom": "Bacteria", "phylum": "Actinomycetota",
        "phylum_alias": "Actinobacteria",
        "class_": "Actinomycetes", "order_": "Kitasatosporales",
        "family_tax": "Streptomycetaceae", "genus": "Streptomyces",
        "species": "Streptomyces coelicolor", "strain": "A3(2)",
        "taxonomic_group": "Actinobacteria",
    },
    "spneumoniae_tigr4": {
        "superkingdom": "Bacteria", "phylum": "Bacillota",
        "phylum_alias": "Firmicutes",
        "class_": "Bacilli", "order_": "Lactobacillales",
        "family_tax": "Streptococcaceae", "genus": "Streptococcus",
        "species": "Streptococcus pneumoniae", "strain": "TIGR4",
        "taxonomic_group": "Firmicutes",
    },
    "synechocystis_6803": {
        "superkingdom": "Bacteria", "phylum": "Cyanobacteriota",
        "phylum_alias": "Cyanobacteria",
        "class_": "Cyanophyceae", "order_": "Synechococcales",
        "family_tax": "Merismopediaceae", "genus": "Synechocystis",
        "species": "Synechocystis sp. PCC 6803", "strain": "PCC 6803",
        "taxonomic_group": "Cyanobacteria",
    },
    "tthermophilus_hb8": {
        "superkingdom": "Bacteria", "phylum": "Deinococcota",
        "phylum_alias": "Deinococcus-Thermus",
        "class_": "Deinococci", "order_": "Thermales",
        "family_tax": "Thermaceae", "genus": "Thermus",
        "species": "Thermus thermophilus", "strain": "HB8",
        "taxonomic_group": "Other_bacteria",
    },
    "vcholerae_n16961": {
        "superkingdom": "Bacteria", "phylum": "Pseudomonadota",
        "phylum_alias": "Proteobacteria",
        "class_": "Gammaproteobacteria", "order_": "Vibrionales",
        "family_tax": "Vibrionaceae", "genus": "Vibrio",
        "species": "Vibrio cholerae", "strain": "N16961",
        "taxonomic_group": "Proteobacteria",
    },
}


# ---------------------------------------------------------------------------
# genomes_manifest.tsv column order — must match schemas/genomes_manifest.md.
# ---------------------------------------------------------------------------

MANIFEST_COLUMNS: tuple[str, ...] = (
    "genome_id", "assembly_name", "assembly_accession",
    "annotation_source", "annotation_version",
    "taxid", "superkingdom", "phylum", "phylum_alias",
    "class_", "order_", "family_tax", "genus", "species", "strain",
    "gc_content", "gc_bin", "taxonomic_group",
    "assembly_level", "total_length_bp", "n_contigs",
    "n_cds_annotated", "n_cds_eligible",
    "download_url", "download_utc",
    "fasta_sha256", "gff_sha256",
    "local_fasta", "local_gff", "local_path",
    "notes",
)


def compute_fasta_stats(fasta_path: Path) -> tuple[int, int, float]:
    """Return `(total_length_bp, n_contigs, gc_content)`."""
    total = 0
    n = 0
    counts: Counter = Counter()
    for _, seq in iter_fasta(fasta_path):
        n += 1
        total += len(seq)
        counts.update(seq)
    gc = counts.get("G", 0) + counts.get("C", 0)
    at = counts.get("A", 0) + counts.get("T", 0)
    gc_frac = gc / (gc + at) if (gc + at) else 0.0
    return total, n, gc_frac


def gc_bin(gc: float) -> str:
    if gc < 0.35:
        return "<35"
    if gc < 0.45:
        return "35-45"
    if gc < 0.55:
        return "45-55"
    if gc < 0.65:
        return "55-65"
    return ">65"


def count_annotated_cds(gff_path: Path) -> int:
    """Count `CDS` feature rows in the GFF. This over-counts multi-exon CDSs
    (rare in bacteria); the extractor writes an authoritative
    `n_cds_annotated` (unique genes with CDS) into cds_metadata.provenance.json
    later.
    """
    n = 0
    for feat in iter_gff(gff_path):
        if isinstance(feat, str):
            continue
        if feat.type == "CDS":
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--fasta_dir", type=Path,
                   default=Path("phase0/genomes/fasta"))
    p.add_argument("--gff_dir", type=Path,
                   default=Path("phase0/genomes/gff3"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/data/genomes_manifest.tsv"))
    p.add_argument("--annotation_source", default="PGAP")
    p.add_argument("--annotation_version", default="",
                   help="Optional annotation version string (leave empty if unknown).")
    p.add_argument("--assembly_level", default="Complete Genome",
                   help="Default assembly_level for these 20 model genomes.")
    p.add_argument("--log_level", default="INFO")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    fasta_dir = args.fasta_dir
    gff_dir = args.gff_dir
    output = args.output

    output.parent.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    missing: list[str] = []
    for genome_id in sorted(TAXONOMY):
        fasta = fasta_dir / f"{genome_id}.fna"
        gff = gff_dir / f"{genome_id}.gff"
        if not fasta.exists() or not gff.exists():
            LOG.warning("skipping %s (missing files: fasta=%s gff=%s)",
                        genome_id, fasta.exists(), gff.exists())
            missing.append(genome_id)
            continue

        LOG.info("processing %s", genome_id)
        pragmas = parse_pragmas(gff)
        total_bp, n_contigs, gc = compute_fasta_stats(fasta)
        n_cds = count_annotated_cds(gff)
        tax = TAXONOMY[genome_id]

        row = {c: "" for c in MANIFEST_COLUMNS}
        row.update({
            "genome_id": genome_id,
            "assembly_name": pragmas.genome_build or "",
            "assembly_accession": pragmas.assembly_accession or "",
            "annotation_source": args.annotation_source,
            "annotation_version": args.annotation_version,
            "taxid": str(pragmas.species_taxid) if pragmas.species_taxid else "",
            "gc_content": f"{gc:.4f}",
            "gc_bin": gc_bin(gc),
            "assembly_level": args.assembly_level,
            "total_length_bp": str(total_bp),
            "n_contigs": str(n_contigs),
            "n_cds_annotated": str(n_cds),
            "n_cds_eligible": "",   # populated by 01_extract_cds.py
            "download_url": "",     # populated when a re-download script exists
            "download_utc": "",
            "fasta_sha256": file_sha256(fasta),
            "gff_sha256": file_sha256(gff),
            "local_fasta": str(fasta),
            "local_gff": str(gff),
            "local_path": str(fasta.parent.parent),
            "notes": "P0-A model organism (Junho set)",
        })
        # Taxonomy fields
        for k in ("superkingdom", "phylum", "phylum_alias",
                  "class_", "order_", "family_tax",
                  "genus", "species", "strain", "taxonomic_group"):
            row[k] = tax.get(k, "")
        rows.append(row)

    with open(output, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS,
                                delimiter="\t", extrasaction="raise",
                                quoting=csv.QUOTE_NONE, escapechar="\\")
        writer.writeheader()
        writer.writerows(rows)

    LOG.info("wrote %d genomes to %s", len(rows), output)
    if missing:
        LOG.warning("missing genomes: %s", ", ".join(missing))

    prov = output.with_suffix(".provenance.json")
    write_provenance_json(
        prov,
        extraction_script="phase0/p0a/00_build_genomes_manifest.py",
        seed=0,
        input_annotations=[{
            "genome_id": r["genome_id"],
            "annotation_source": r["annotation_source"],
            "assembly_accession": r["assembly_accession"],
            "taxid": r["taxid"],
            "fasta_path": r["local_fasta"],
            "gff_path": r["local_gff"],
            "fasta_sha256": r["fasta_sha256"],
            "gff_sha256": r["gff_sha256"],
        } for r in rows],
        tool_versions={"python": sys.version.split()[0]},
        extra={
            "row_count": len(rows),
            "missing_genomes": missing,
            "phase": "P0-A",
        },
    )
    LOG.info("wrote provenance to %s", prov)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
