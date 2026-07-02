# `genomes_manifest.tsv` schema

**Version:** 0.1 (draft).
**Aligned to:** Final Phase 0 Plan §5 (Genome selection), §5.2 (Taxonomic composition), §6 (Dataset design).
**Purpose:** Canonical list of genomes selected for the benchmark. Produced during genome selection, read by CDS extraction, atlas construction, and any taxonomy-balanced sampling. Freezes what "our 40 genomes" means before we spend GPU time on them.

## Columns

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `genome_id` | str | no | Assembly accession. RefSeq preferred (`GCF_…`), else GenBank (`GCA_…`), else IMG taxon OID prefixed `IMG_`. **Primary key.** |
| `assembly_name` | str | no | Assembly name from source (e.g. `ASM584v2`). |
| `annotation_source` | str | no | One of `PGAP`, `IMG`, `GTDB_mapped`. |
| `annotation_version` | str | no | Version string of the annotation (e.g. PGAP `2024-06-27`). |
| `taxid` | int64 | no | NCBI taxonomy ID for the genome. |
| `superkingdom` | str | no | `Bacteria` or `Archaea`. Eukaryotic/viral entries are excluded from P0-B per §5. |
| `phylum` | str | no | Taxonomic phylum (GTDB-style names where they differ from NCBI: e.g. `Bacillota` not `Firmicutes`; note the alias in `phylum_alias`). |
| `phylum_alias` | str | yes | Comma-separated alternative names (e.g. `Firmicutes` for `Bacillota`), if any. |
| `class_` | str | yes | Taxonomic class. |
| `order_` | str | yes | Taxonomic order. |
| `family_tax` | str | yes | Taxonomic family. |
| `genus` | str | no | Taxonomic genus. Required for leave-genus-out splits. |
| `species` | str | no | Taxonomic species. |
| `strain` | str | yes | Strain designation if applicable. |
| `gc_content` | float32 | no | Whole-genome GC fraction from assembly report. |
| `gc_bin` | str | no | One of `<35`, `35-45`, `45-55`, `55-65`, `>65` per §5.2. Used to enforce GC coverage in genome selection. |
| `taxonomic_group` | str | no | One of `Proteobacteria`, `Firmicutes`, `Actinobacteria`, `Bacteroidota`, `Cyanobacteria`, `Spirochaetota_or_AT_rich`, `Other_bacteria`, `Archaea` per §5.2 target composition. |
| `assembly_level` | str | no | `Complete Genome`, `Chromosome`, `Scaffold`, `Contig`. Fragmented assemblies excluded per §5. |
| `total_length_bp` | int64 | no | Genome length in bp. |
| `n_contigs` | int64 | no | Number of contigs. |
| `n_cds_annotated` | int64 | no | Number of CDSs in the source annotation. |
| `n_cds_eligible` | int64 | yes | Number of CDSs passing §7 criteria (populated after extraction). |
| `download_url` | str | no | Direct URL used to download the assembly + annotation. |
| `download_utc` | str | no | ISO-8601 UTC timestamp of download. |
| `fasta_sha256` | str | no | SHA-256 of the genome nucleotide FASTA (`.fna.gz`). |
| `gff_sha256` | str | no | SHA-256 of the annotation GFF/GBFF. |
| `local_path` | str | no | Filesystem path (relative to `phase0/data/genomes/`) where the assembly + annotation are stored. |
| `notes` | str | yes | Free-text — reason for inclusion, known caveats, deviations from the target composition. |

## Row-count target

- **P0-A:** ~20 genomes (Junho's PGAP set). No enforcement of §5.2 composition; the goal is smoke testing.
- **P0-B:** exactly 40 genomes matching §5.2 composition and §5.2 GC coverage. Selection deviations recorded in `notes`.
- **P0-C:** 80–120 genomes, may relax composition.

## Related files

- `phase0/data/genomes/{genome_id}/` — per-genome FASTA + GFF live here, reference via `local_path`.
- `phase0/schemas/cds_metadata.md` — every row's `genome_id` must resolve to a row in this table.

## Provenance

Ship a `genomes_manifest.provenance.json` alongside recording:
- code_commit, seed
- source data listing (RefSeq assembly summary URL + SHA, GTDB version, IMG version)
- selection criteria applied (composition targets, GC targets, exclusion filters)
- any manual overrides
