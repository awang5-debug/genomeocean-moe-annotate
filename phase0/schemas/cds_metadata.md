# `cds_metadata.tsv` schema

**Version:** 0.1 (draft — freeze before P0-B).
**Aligned to:** Final Phase 0 Plan §8 "Required metadata"; Final Plan §16.1 `cds_manifest.tsv`.
**Scope:** One row per candidate CDS across all genomes in the benchmark. Contains everything the retrieval, baseline, leakage, and evaluation code needs, without ever loading a FASTA. Vector-valued features (codon usage, aa composition) are stored in an aligned sidecar to keep the TSV grep-able and small.

## Files in this table's group

| File | Purpose |
|------|---------|
| `cds_metadata.tsv` | Primary metadata table. **Row order is the canonical CDS ordering.** All sidecar arrays must be aligned to this row order. |
| `cds_sequences.fna` | Strand-corrected nucleotide sequences. Header = `cds_id`. |
| `protein_sequences.faa` | Translated protein sequences. Header = `cds_id`. |
| `cds_vectors.npz` | Aligned vector features: `codon_usage` (N×64), `aa_composition` (N×20), `tetranucleotide` (N×256). |
| `cds_metadata.schema.json` | Machine-readable schema (frictionless-data table-schema compatible) — generated from this doc. |
| `cds_metadata.provenance.json` | Extraction provenance: source annotations, download dates, tool versions, code commit, seed. |

## CDS ID format

```
{genome_id}|{contig_id}|{start}|{end}|{strand}|{gene_index}
```

- `genome_id` — RefSeq/IMG/GTDB accession (e.g. `GCF_000005845.2`).
- `contig_id` — replicon/contig accession within the genome (e.g. `NC_000913.3`).
- `start`, `end` — 1-based inclusive coordinates on the contig, always in `start ≤ end` order regardless of strand.
- `strand` — `+` or `-`.
- `gene_index` — 0-based ordinal index of the gene along the contig in the source annotation, deterministic across re-runs.

`cds_id` is the sole join key across every other file in the benchmark.

## Columns

Types follow pandas/pyarrow conventions. `nullable = no` columns must be non-empty for eligible rows; nullable columns are `""` (empty string) when unavailable.

### Identity and coordinates

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `cds_id` | str | no | Stable ID per format above. **Primary key.** |
| `genome_id` | str | no | Genome accession. |
| `contig_id` | str | no | Contig/replicon accession. |
| `start` | int64 | no | 1-based inclusive start on contig. |
| `end` | int64 | no | 1-based inclusive end on contig. |
| `strand` | str | no | `+` or `-`. |
| `gene_index` | int64 | no | Ordinal index of gene on contig (deterministic). |

### Sequence characteristics (post strand-correction)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `nt_length` | int64 | no | Nucleotide length = `end - start + 1`. Must be divisible by 3 for eligible rows (§7). |
| `aa_length` | int64 | no | Protein length in amino acids. |
| `gc_content` | float32 | no | Fraction G+C in the strand-corrected nucleotide sequence. |
| `gc3_content` | float32 | no | Fraction G+C at 3rd codon position. |
| `ambiguous_frac` | float32 | no | Fraction of non-`ACGT` bases. Must be ≤0.01 for eligible rows (§7). |
| `nt_sha1` | str | no | SHA-1 hex of strand-corrected nucleotide sequence (traceability + dedup). |
| `aa_sha1` | str | no | SHA-1 hex of translated protein sequence. |

### Eligibility flags (§7 CDS inclusion criteria)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `pseudogene_flag` | bool | no | Annotated as pseudogene (`gene_biotype=pseudogene` or `pseudo=true`). |
| `partial_flag` | bool | no | Annotated as partial (`partial=true` on gene or CDS, or `nt_length % 3 != 0`). |
| `internal_stop_flag` | bool | no | Translated protein contains an internal stop codon (excluding the terminal stop). |
| `nonstandard_code_flag` | bool | no | Uses a non-standard genetic code (`transl_table != 11`). |
| `low_complexity_flag` | bool | no | Amino-acid Shannon entropy below `--low_complexity_entropy` (default 2.5 nats; max is `log(20)≈3.00`). **Flag only — does not affect `eligible` by default; used to build the low-complexity stress subset (§16 Regime T4).** |
| `eligible` | bool | no | `True` iff row passes **all** of: `not pseudogene_flag`, `not partial_flag`, `not internal_stop_flag`, `not nonstandard_code_flag`, `nt_length % 3 == 0`, `aa_length >= --min_aa_length` (default 33), `ambiguous_frac <= --max_ambig_frac` (default 0.01). Downstream evaluation uses `eligible == True` unless a stress-test regime says otherwise. |

### Taxonomy

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `taxid` | int64 | yes | NCBI taxonomy ID. |
| `superkingdom` | str | yes | Bacteria / Archaea / (Eukaryota — excluded from P0). |
| `phylum` | str | yes | Taxonomic phylum. |
| `class_` | str | yes | Taxonomic class (trailing underscore avoids Python-keyword collision). |
| `order_` | str | yes | Taxonomic order (trailing underscore for parity). |
| `family_tax` | str | yes | Taxonomic family. **Distinct from protein family below.** |
| `genus` | str | yes | Taxonomic genus — used for leave-genus-out splits and cross-genus support checks. |
| `species` | str | yes | Taxonomic species — used for leave-species-out variants. |

### Annotation labels — raw fields

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `product_name` | str | yes | Raw product name from source annotation (PGAP / IMG / …). |
| `product_is_generic` | bool | no | `True` if product matches the generic-label deny list (§9). |
| `pfam_ids` | str | yes | `\|`-separated Pfam accessions (e.g. `PF00001\|PF00005`). Empty string if none. |
| `interpro_ids` | str | yes | `\|`-separated InterPro accessions. |
| `tigrfam_ids` | str | yes | `\|`-separated TIGRFAM accessions. |
| `eggnog_og` | str | yes | eggNOG ortholog group ID. |
| `cog_id` | str | yes | COG ID. |
| `kegg_ko` | str | yes | KEGG orthology (KO) ID. |

### Annotation labels — derived (populated by label pipeline)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `primary_family_label` | str | yes | Family label assigned by the §9 hierarchy: Pfam → InterPro → TIGRFAM → eggNOG → KEGG → COG → PGAP-if-specific. Empty if none of the sources yielded a non-generic label. |
| `primary_family_source` | str | yes | Which source produced `primary_family_label`. One of: `pfam`, `interpro`, `tigrfam`, `eggnog`, `kegg`, `cog`, `pgap`, or empty. |
| `broad_label` | str | yes | Broad-function label from `broad_label_rules.yaml` (§9). Controlled vocabulary; one of 20 categories. |
| `domain_architecture` | str | yes | `\|`-separated ordered domain string, e.g. `ABC_tran\|TM_region`. Empty if single-domain or no Pfam/InterPro evidence. |
| `label_confidence` | str | no | One of `high`, `medium`, `low`, `none`. Reflects source hierarchy position and generic-label filtering. |

### Splits (populated by split pipeline)

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `split_random` | str | no | One of `atlas`, `calibration`, `query`, `excluded`. |
| `split_leave_genome` | str | no | Same values, but assignment respects leave-genome-out constraint. |
| `split_leave_genus` | str | no | Same values, leave-genus-out. |
| `cluster_90` | str | no | Identity cluster ID at 90% aa identity (MMseqs2 easy-cluster). |
| `cluster_70` | str | no | Identity cluster ID at 70% aa identity. |
| `cluster_50` | str | no | Identity cluster ID at 50% aa identity. |

`atlas` / `calibration` / `query` / `excluded` are the four allowed states so query-time atlas removal at `medium` / `hard` / `very_hard` identity settings can be computed by intersecting `cluster_XX`.

## Sidecar: `cds_vectors.npz`

Row order **must** match `cds_metadata.tsv`. Store:

| Array | Shape | Dtype | Definition |
|-------|-------|-------|------------|
| `codon_usage` | (N, 64) | float32 | Frequency of each of the 64 codons in the strand-corrected CDS. Rows sum to 1 (or 0 if `nt_length == 0`). |
| `aa_composition` | (N, 20) | float32 | Frequency of each canonical amino acid in the translated protein. Rows sum to 1 (or 0 if `aa_length == 0`). |
| `tetranucleotide` | (N, 256) | float32 | Frequency of each 4-mer in the strand-corrected CDS. Rows sum to 1 (excluding k-mers containing ambiguous bases). |

Composition baselines (BC-family; Plan §14) read this file directly and never touch the FASTA.

## Deterministic column ordering

The **47 columns** above must appear in this exact order in every `cds_metadata.tsv` produced by the pipeline. Consumers may reference columns by name (recommended) or index (allowed). The canonical column list lives in `phase0/lib/schema_columns.py` as `CDS_METADATA_COLUMNS` and is unit-testable against this doc.

Section counts:

| Section | # columns |
|---------|-----------|
| Identity and coordinates | 7 |
| Sequence characteristics | 7 |
| Eligibility flags | 6 |
| Taxonomy | 8 |
| Annotation labels — raw | 8 |
| Annotation labels — derived | 5 |
| Splits | 6 |
| **Total** | **47** |

## Extraction provenance

`cds_metadata.provenance.json` records, at minimum:

```json
{
  "generated_utc": "ISO-8601 timestamp",
  "code_commit": "git SHA of the extraction code",
  "extraction_script": "path/relative/to/repo",
  "seed": 0,
  "input_annotations": [
    {"genome_id": "…", "annotation_source": "PGAP|IMG|GTDB", "accession": "…", "download_utc": "…", "file_sha256": "…"}
  ],
  "tool_versions": {
    "biopython": "…", "hmmer": "…", "mmseqs2": "…", "diamond": "…"
  },
  "genetic_code": 11,
  "row_count": 0,
  "eligible_row_count": 0
}
```

## Change control

- Draft revisions may edit this doc.
- **Once P0-A completes**, the schema is frozen for the duration of P0-B and P0-C. Column additions require a version bump and re-extraction.
- Column removals are not allowed. Deprecated columns are marked in a `# Deprecated` section but kept in the TSV to preserve reproducibility of prior runs.

## Related plan sections

- Phase 0 Plan §7 (CDS inclusion criteria)
- Phase 0 Plan §8 (Required metadata) — this file's authority
- Phase 0 Plan §9 (Label design and hierarchy)
- Phase 0 Plan §10 (Atlas and split design)
- Phase 0 Plan §11 (Sequence identity controls)
- Final Plan §16.1 (Required files list)
