#!/usr/bin/env python3
"""Extract CDSs from Junho's P0-A genome set into schema-compliant files.

Reads:
- `phase0/data/genomes_manifest.tsv` — one row per genome (P0-A subset).
- `phase0/genomes/fasta/{filename}.fna` — nucleotide FASTA per genome.
- `phase0/genomes/gff3/{filename}.gff` — NCBI RefSeq GFF3 per genome.

Writes (into `--output_dir`, default `phase0/cds/`):
- `cds_metadata.tsv` — 47-column table matching `schemas/cds_metadata.md`.
- `cds_sequences.fna` — strand-corrected nucleotide sequences.
- `protein_sequences.faa` — translated protein sequences.
- `cds_metadata.provenance.json` — extraction provenance.

Vector features (codon usage, aa composition, tetranucleotide) are **not**
written here — a separate `01b_compute_cds_vectors.py` produces
`cds_vectors.npz` on a compute node where numpy is available.

Stdlib-only. Runs on the login node.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Iterable, Iterator

# Make phase0/lib importable when running as a script.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.codon_utils import (  # noqa: E402
    aa_shannon_entropy, ambiguous_frac, gc3_content, gc_content,
    has_internal_stop, revcomp, translate,
)
from lib.fasta_io import iter_fasta, write_fasta_record  # noqa: E402
from lib.gff_io import GffFeature, iter_gff, parse_pragmas  # noqa: E402
from lib.provenance import file_sha256, write_provenance_json  # noqa: E402
from lib.schema_columns import (  # noqa: E402
    CDS_METADATA_COLUMNS, empty_row, format_row, header_line,
)


LOG = logging.getLogger("extract_cds")


# ---------------------------------------------------------------------------
# Generic product-name deny list (§9 "generic-label"). Small conservative set;
# the authoritative version lives in `phase0/data/broad_label_rules.yaml` and
# will replace this once that file is produced.
# ---------------------------------------------------------------------------

_GENERIC_PRODUCT_SUBSTRINGS: tuple[str, ...] = (
    "hypothetical protein",
    "uncharacterized protein",
    "predicted protein",
    "putative protein",
    "conserved hypothetical",
    "protein of unknown function",
    "duf",  # DUF#### families are considered generic for labelling purposes
    "unknown function",
)


def is_generic_product(name: str) -> bool:
    if not name:
        return True
    lower = name.lower()
    return any(s in lower for s in _GENERIC_PRODUCT_SUBSTRINGS)


# ---------------------------------------------------------------------------
# GFF grouping — CDS features are grouped by their `Parent=` gene ID so that
# multi-segment CDSs (rare in bacteria, occasional in archaea) are handled
# correctly. Genes without a CDS feature (RNA genes, pseudogenes without a
# transcript) are skipped.
# ---------------------------------------------------------------------------

def _first_parent(attrs: dict[str, str]) -> str:
    p = attrs.get("Parent", "")
    if "," in p:
        p = p.split(",", 1)[0]
    return p


def _extract_pfam_from_dbxref(dbxref: str) -> str:
    """Return `|`-joined Pfam accessions found in a comma-separated Dbxref."""
    if not dbxref:
        return ""
    out = []
    for token in dbxref.split(","):
        token = token.strip()
        if token.startswith("Pfam:"):
            out.append(token.split(":", 1)[1])
    return "|".join(out)


def _extract_ids_by_prefix(dbxref: str, prefix: str) -> str:
    if not dbxref:
        return ""
    out = []
    for token in dbxref.split(","):
        token = token.strip()
        if token.startswith(prefix):
            out.append(token.split(":", 1)[1])
    return "|".join(out)


def _collect_gene_features(gff_path: Path) -> tuple[
    dict[str, GffFeature],           # gene_id -> "gene" or "pseudogene" feature
    dict[str, list[GffFeature]],     # gene_id -> [CDS segments]
    set[str],                        # pseudogene IDs
    set[int],                        # transl_table values observed
]:
    genes: dict[str, GffFeature] = {}
    cds_by_gene: dict[str, list[GffFeature]] = defaultdict(list)
    pseudogenes: set[str] = set()
    transl_tables: set[int] = set()

    # Fallback for CDS with no Parent: use the CDS ID as its own gene ID.
    orphan_counter = 0

    for feat in iter_gff(gff_path):
        if isinstance(feat, str):
            continue
        if feat.type == "gene":
            gid = feat.attributes.get("ID", "")
            if gid:
                genes[gid] = feat
                if feat.attributes.get("gene_biotype", "") in {
                    "pseudogene", "pseudo",
                } or feat.attributes.get("pseudo", "") == "true":
                    pseudogenes.add(gid)
        elif feat.type == "pseudogene":
            gid = feat.attributes.get("ID", "")
            if gid:
                genes[gid] = feat
                pseudogenes.add(gid)
        elif feat.type == "CDS":
            parent = _first_parent(feat.attributes)
            if not parent:
                orphan_counter += 1
                parent = f"orphan_{orphan_counter}"
                genes[parent] = feat  # use CDS row as its own "gene"
            cds_by_gene[parent].append(feat)
            try:
                transl_tables.add(int(feat.attributes.get("transl_table", "11")))
            except ValueError:
                pass

    return genes, cds_by_gene, pseudogenes, transl_tables


def _order_genes_on_contigs(
    genes: dict[str, GffFeature],
) -> dict[str, list[tuple[int, str]]]:
    """Return {contig_id: [(start, gene_id), ...]} sorted by start.

    `gene_index` (schema-required) is the 0-based index of the gene within its
    contig using this ordering. Deterministic across re-runs because the
    ordering key is `(start, gene_id)` — ties on start are broken by
    lexicographic gene_id.
    """
    on_contig: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for gid, feat in genes.items():
        on_contig[feat.seqid].append((feat.start, gid))
    for lst in on_contig.values():
        lst.sort()  # (start, gid)
    return dict(on_contig)


# ---------------------------------------------------------------------------
# Per-genome extraction.
# ---------------------------------------------------------------------------

def _sha1_hex(s: str) -> str:
    return hashlib.sha1(s.encode("ascii", errors="replace")).hexdigest()


def _build_cds_id(
    genome_id: str, contig_id: str, start: int, end: int, strand: str, gene_index: int,
) -> str:
    return f"{genome_id}|{contig_id}|{start}|{end}|{strand}|{gene_index}"


def extract_genome(
    genome_id: str,
    fasta_path: Path,
    gff_path: Path,
    taxonomy: dict[str, str],
    *,
    min_aa_length: int,
    max_ambig_frac: float,
    low_complexity_entropy: float,
) -> Iterator[tuple[dict[str, object], str, str]]:
    """Yield `(metadata_row, nt_sequence, protein_sequence)` for each CDS.

    `metadata_row` is a dict keyed by `CDS_METADATA_COLUMNS` names (missing
    columns get filled with schema defaults by the caller). `nt_sequence` is
    strand-corrected. `protein_sequence` is translated up to (but excluding)
    the trailing stop codon; a trailing `*` is only present if the CDS lacked
    a stop codon at its 3' end.
    """
    LOG.info("loading %s", fasta_path.name)
    contigs: dict[str, str] = {}
    for header, seq in iter_fasta(fasta_path):
        seq_id = header.split(None, 1)[0]
        contigs[seq_id] = seq

    LOG.info("parsing GFF %s", gff_path.name)
    genes, cds_by_gene, pseudogenes, transl_tables = _collect_gene_features(gff_path)
    genes_on_contigs = _order_genes_on_contigs(genes)

    # Build gene_index lookup
    gene_index_of: dict[str, int] = {}
    for contig, lst in genes_on_contigs.items():
        for idx, (_, gid) in enumerate(lst):
            gene_index_of[gid] = idx

    n_cds = 0
    for contig, lst in genes_on_contigs.items():
        if contig not in contigs:
            LOG.warning("%s: contig %s in GFF missing from FASTA; skipping",
                        genome_id, contig)
            continue
        for _, gid in lst:
            segments = cds_by_gene.get(gid)
            if not segments:
                continue
            n_cds += 1
            row = _process_gene(
                genome_id=genome_id,
                gene_id=gid,
                gene_feat=genes[gid],
                segments=segments,
                contigs=contigs,
                gene_index=gene_index_of[gid],
                pseudogene=(gid in pseudogenes),
                taxonomy=taxonomy,
                min_aa_length=min_aa_length,
                max_ambig_frac=max_ambig_frac,
                low_complexity_entropy=low_complexity_entropy,
            )
            if row is None:
                continue
            meta, nt_seq, protein = row
            yield meta, nt_seq, protein

    LOG.info("%s: emitted %d CDS records (transl_tables observed: %s)",
             genome_id, n_cds, sorted(transl_tables))


def _process_gene(
    *,
    genome_id: str,
    gene_id: str,
    gene_feat: GffFeature,
    segments: list[GffFeature],
    contigs: dict[str, str],
    gene_index: int,
    pseudogene: bool,
    taxonomy: dict[str, str],
    min_aa_length: int,
    max_ambig_frac: float,
    low_complexity_entropy: float,
) -> tuple[dict[str, object], str, str] | None:
    """Return `(row, nt_seq, protein)` for one gene, or None if the CDS
    segments are unusable (e.g. missing contig)."""

    segments = sorted(segments, key=lambda f: f.start)
    first = segments[0]
    contig_id = first.seqid
    strand = first.strand
    # Coordinates: overall span from earliest start to latest end.
    span_start = min(s.start for s in segments)
    span_end = max(s.end for s in segments)

    contig_seq = contigs.get(contig_id)
    if contig_seq is None:
        return None

    # Extract nucleotide sequence in genomic order, then rev-comp for minus.
    parts: list[str] = []
    for seg in segments:
        parts.append(contig_seq[seg.start - 1:seg.end])
    nt_seq = "".join(parts)
    if strand == "-":
        nt_seq = revcomp(nt_seq)

    # Partial? NCBI sets `partial=true` on the gene feature and/or CDS.
    partial_flag = (
        gene_feat.attributes.get("partial", "") == "true"
        or any(seg.attributes.get("partial", "") == "true" for seg in segments)
        # Some annotators use `<start` / `>end` sentinels which we can't see
        # after GFF parsing, but a length not divisible by 3 is another signal
        # of a fragment.
        or (len(nt_seq) % 3 != 0)
    )

    # Translate the full sequence; downstream eligibility checks trim the
    # trailing stop as expected.
    protein = translate(nt_seq)
    protein_body = protein.rstrip("*")  # strip trailing stop(s) only
    aa_length = len(protein_body)

    # Aggregate CDS-level attributes from the first segment (product / protein_id
    # are typically identical across segments of the same CDS).
    attrs = first.attributes
    product_name = attrs.get("product", "")
    transl_table = int(attrs.get("transl_table", "11") or "11")

    # Extract raw label sources from Dbxref (partial coverage — most eggNOG /
    # KEGG / COG IDs are not in RefSeq Dbxref; they will be filled by
    # 04_traditional_labels.py). Pfam IDs sometimes appear directly in Dbxref.
    dbxref = attrs.get("Dbxref", "")
    pfam_ids = _extract_pfam_from_dbxref(dbxref)
    interpro_ids = _extract_ids_by_prefix(dbxref, "InterPro:")
    tigrfam_ids = _extract_ids_by_prefix(dbxref, "TIGRFAMs:") or \
        _extract_ids_by_prefix(dbxref, "TIGRFAM:")

    # Eligibility flags
    internal_stop = has_internal_stop(nt_seq)
    ambig = ambiguous_frac(nt_seq)
    nonstd = (transl_table != 11)
    entropy = aa_shannon_entropy(protein_body)
    low_complexity = (entropy < low_complexity_entropy)

    div_by_3 = (len(nt_seq) % 3 == 0)
    long_enough = (aa_length >= min_aa_length)
    ambig_ok = (ambig <= max_ambig_frac)

    eligible = (
        not pseudogene
        and not partial_flag
        and not internal_stop
        and not nonstd
        and div_by_3
        and long_enough
        and ambig_ok
    )

    row = empty_row()
    row.update({
        "cds_id": _build_cds_id(genome_id, contig_id, span_start, span_end, strand, gene_index),
        "genome_id": genome_id,
        "contig_id": contig_id,
        "start": span_start,
        "end": span_end,
        "strand": strand,
        "gene_index": gene_index,

        "nt_length": len(nt_seq),
        "aa_length": aa_length,
        "gc_content": round(gc_content(nt_seq), 6),
        "gc3_content": round(gc3_content(nt_seq), 6),
        "ambiguous_frac": round(ambig, 6),
        "nt_sha1": _sha1_hex(nt_seq),
        "aa_sha1": _sha1_hex(protein_body),

        "pseudogene_flag": pseudogene,
        "partial_flag": partial_flag,
        "internal_stop_flag": internal_stop,
        "nonstandard_code_flag": nonstd,
        "low_complexity_flag": low_complexity,
        "eligible": eligible,

        # Taxonomy pulled from the genomes_manifest row for this genome
        "taxid": taxonomy.get("taxid", ""),
        "superkingdom": taxonomy.get("superkingdom", ""),
        "phylum": taxonomy.get("phylum", ""),
        "class_": taxonomy.get("class_", ""),
        "order_": taxonomy.get("order_", ""),
        "family_tax": taxonomy.get("family_tax", ""),
        "genus": taxonomy.get("genus", ""),
        "species": taxonomy.get("species", ""),

        "product_name": product_name,
        "product_is_generic": is_generic_product(product_name),
        "pfam_ids": pfam_ids,
        "interpro_ids": interpro_ids,
        "tigrfam_ids": tigrfam_ids,
        # eggnog_og / cog_id / kegg_ko intentionally empty here — filled by
        # 04_traditional_labels.py once eggNOG-mapper / DIAMOND-vs-COG run.
    })

    return row, nt_seq, protein_body


# ---------------------------------------------------------------------------
# Manifest / driver
# ---------------------------------------------------------------------------

def _load_manifest(path: Path) -> list[dict[str, str]]:
    with open(path, "r") as f:
        reader = csv.DictReader(f, delimiter="\t")
        rows = list(reader)
    LOG.info("loaded %d genomes from %s", len(rows), path)
    return rows


def _resolve_paths(
    row: dict[str, str], fasta_dir: Path, gff_dir: Path,
) -> tuple[Path, Path]:
    """Resolve `(fasta_path, gff_path)` for one manifest row.

    Preference order:
    1. Explicit `local_fasta` / `local_gff` columns if present in the manifest.
    2. `{fasta_dir}/{genome_id}.fna` then `.fna.gz`.
    3. `{gff_dir}/{genome_id}.gff` then `.gff.gz`.
    """
    gid = row["genome_id"]
    if row.get("local_fasta"):
        fasta = Path(row["local_fasta"])
    else:
        fasta = fasta_dir / f"{gid}.fna"
        if not fasta.exists():
            fasta = fasta_dir / f"{gid}.fna.gz"
    if row.get("local_gff"):
        gff = Path(row["local_gff"])
    else:
        gff = gff_dir / f"{gid}.gff"
        if not gff.exists():
            gff = gff_dir / f"{gid}.gff.gz"

    if not fasta.exists():
        raise FileNotFoundError(f"FASTA not found for {gid}: tried .fna and .fna.gz under {fasta_dir}")
    if not gff.exists():
        raise FileNotFoundError(f"GFF not found for {gid}: tried .gff and .gff.gz under {gff_dir}")
    return fasta, gff


def _taxonomy_from_row(row: dict[str, str]) -> dict[str, str]:
    """Extract only the taxonomy fields relevant to cds_metadata.tsv."""
    keys = ("taxid", "superkingdom", "phylum",
            "class_", "order_", "family_tax", "genus", "species")
    return {k: (row.get(k, "") or "") for k in keys}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--manifest", type=Path, required=True,
                   help="Path to genomes_manifest.tsv")
    p.add_argument("--fasta_dir", type=Path, required=True,
                   help="Directory of per-genome FASTA (.fna) files")
    p.add_argument("--gff_dir", type=Path, required=True,
                   help="Directory of per-genome GFF3 (.gff) files")
    p.add_argument("--output_dir", type=Path, required=True,
                   help="Where to write cds_metadata.tsv, cds_sequences.fna, "
                        "protein_sequences.faa, cds_metadata.provenance.json")
    p.add_argument("--min_aa_length", type=int, default=33,
                   help="Minimum protein length (aa) for eligibility. "
                        "Default 33 (≈100 nt).")
    p.add_argument("--max_ambig_frac", type=float, default=0.01,
                   help="Maximum fraction of non-ACGT bases for eligibility "
                        "(§7 default 0.01).")
    p.add_argument("--low_complexity_entropy", type=float, default=2.5,
                   help="AA Shannon entropy below this flags low-complexity "
                        "(default 2.5 nats; max=log(20)≈3.00).")
    p.add_argument("--seed", type=int, default=0,
                   help="Recorded in provenance JSON (extractor is deterministic).")
    p.add_argument("--log_level", default="INFO", choices=("DEBUG", "INFO", "WARNING", "ERROR"))
    args = p.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    tsv_path = args.output_dir / "cds_metadata.tsv"
    nt_fa_path = args.output_dir / "cds_sequences.fna"
    aa_fa_path = args.output_dir / "protein_sequences.faa"
    prov_path = args.output_dir / "cds_metadata.provenance.json"

    manifest = _load_manifest(args.manifest)
    input_annotations: list[dict] = []
    n_rows = 0
    n_eligible = 0
    per_genome_counts: list[tuple[str, int, int]] = []

    with open(tsv_path, "w") as tsv, \
         open(nt_fa_path, "w") as nt_fa, \
         open(aa_fa_path, "w") as aa_fa:

        tsv.write(header_line() + "\n")

        for row in manifest:
            gid = row["genome_id"]
            try:
                fasta_path, gff_path = _resolve_paths(row, args.fasta_dir, args.gff_dir)
            except FileNotFoundError as e:
                LOG.error("skipping %s: %s", gid, e)
                continue

            pragmas = parse_pragmas(gff_path)
            input_annotations.append({
                "genome_id": gid,
                "annotation_source": row.get("annotation_source", "PGAP"),
                "annotation_version": row.get("annotation_version", ""),
                "assembly_accession": row.get("assembly_accession",
                                              pragmas.assembly_accession or ""),
                "taxid": row.get("taxid", str(pragmas.species_taxid or "")),
                "fasta_path": str(fasta_path),
                "gff_path": str(gff_path),
                "fasta_sha256": file_sha256(fasta_path),
                "gff_sha256": file_sha256(gff_path),
                "genome_build": pragmas.genome_build,
                "processor": pragmas.processor,
                "gff_version": pragmas.gff_version,
            })

            genome_n = 0
            genome_elig = 0
            taxonomy = _taxonomy_from_row(row)
            for meta, nt_seq, protein in extract_genome(
                gid, fasta_path, gff_path, taxonomy,
                min_aa_length=args.min_aa_length,
                max_ambig_frac=args.max_ambig_frac,
                low_complexity_entropy=args.low_complexity_entropy,
            ):
                tsv.write("\t".join(format_row(meta)) + "\n")
                write_fasta_record(nt_fa, meta["cds_id"], nt_seq)
                write_fasta_record(aa_fa, meta["cds_id"], protein)
                genome_n += 1
                if meta["eligible"]:
                    genome_elig += 1

            per_genome_counts.append((gid, genome_n, genome_elig))
            n_rows += genome_n
            n_eligible += genome_elig
            LOG.info("%s: %d CDSs (%d eligible)", gid, genome_n, genome_elig)

    LOG.info("wrote %d CDS rows (%d eligible) to %s", n_rows, n_eligible, tsv_path)

    write_provenance_json(
        prov_path,
        extraction_script="phase0/p0a/01_extract_cds.py",
        seed=args.seed,
        input_annotations=input_annotations,
        tool_versions={"python": sys.version.split()[0]},
        extra={
            "row_count": n_rows,
            "eligible_row_count": n_eligible,
            "per_genome_counts": [
                {"genome_id": g, "n_cds": n, "n_eligible": e}
                for g, n, e in per_genome_counts
            ],
            "cli_args": {
                "min_aa_length": args.min_aa_length,
                "max_ambig_frac": args.max_ambig_frac,
                "low_complexity_entropy": args.low_complexity_entropy,
            },
        },
    )
    LOG.info("wrote provenance to %s", prov_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
