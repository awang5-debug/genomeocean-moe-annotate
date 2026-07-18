# Phase 2 CDS extract — LRC handoff

**Date:** 2026-07-17  
**Status:** Download complete (150/150). Extract wiring ready on Dori; sync then run on LRC.

## Inputs (already on LRC)

| Path | Expected |
|------|----------|
| `phase0/data/phase2_panel_genomes.tsv` | SHA `0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449` |
| `$PHASE2_FASTA_DIR/*.fna.gz` | 150 |
| `$PHASE2_GFF_DIR/*.gff.gz` | 150 |

## Sync (Dori → laptop → LRC)

Dori tarball: `~/phase2_extract_sync.tar.gz` (gzip-aware extract + manifest builder + submit script).

On LRC repo root:

```bash
tar -xzf ~/phase2_extract_sync.tar.gz
```

## Run

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
export PHASE2_PANEL=$PWD/phase0/data/phase2_panel_genomes.tsv
export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2

bash submit/p0a/run_phase2_extract.sh --smoke
bash submit/p0a/run_phase2_extract.sh
# or: sbatch submit/p0a/run_phase2_extract.sh
```

Smoke writes to `${PHASE2_CDS_DIR}_smoke2` (2 genomes). Full writes to `PHASE2_CDS_DIR`.

## Local Dori preflight (already done)

One-genome gzip extract OK: `GCF_000284315.1` → 2431 CDS (2387 eligible).

## Return to coder

Paste:

- smoke: `cds_rows=… eligible=… genomes=2`
- full: `cds_rows=… eligible=… genomes=150`
- paths to `cds_metadata.tsv`, `cds_sequences.fna`, `protein_sequences.faa`

## Explicit non-claims

Extract ≠ labels/identity complete; ≠ DIAMOND; ≠ panel/annotator Pass.
