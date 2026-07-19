# LRC job checklist (Phase 2) — for AW

Run these **after** panel freeze on Dori (coder will say when `phase0/data/phase2_panel_genomes.tsv` exists). Sync Dori scaffold → LRC before heavy jobs (`git` / rsync scripts as usual).

## Already done on Dori (do not redo)

- [x] Restore G1 per-query TSVs; `audit_ready=true`
- [x] Win/harm audit; tip AW/2026-07-17; lock `F7_pca20`
- [x] Hidden + protein-LM **spec** lock (extraction still pending)
- [x] **Panel freeze:** `phase0/data/phase2_panel_genomes.tsv` (75/75; SHA in panel provenance)

## Done — panel genome download (LRC)

- [x] Sync panel + fetch script via laptop bridge
- [x] Panel SHA `0ee71c349a405025ac779bfa6733496887e115b245a5546e3944bda04b946449`
- [x] `fasta=150/150`, `gff=150/150` under scratch `phase0/genomes/phase2/{fasta,gff3}`

## Next — CDS extract (gzip-aware)

1. Sync extract package from Dori → laptop → LRC (`~/phase2_extract_sync.tar.gz` on Dori):
   ```bash
   # on LRC, from repo root:
   tar -xzf ~/phase2_extract_sync.tar.gz
   ```
2. Smoke then full:
   ```bash
   export PHASE2_PANEL=$PWD/phase0/data/phase2_panel_genomes.tsv
   export PHASE2_FASTA_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/fasta
   export PHASE2_GFF_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/phase2/gff3
   export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2
   bash submit/p0a/run_phase2_extract.sh --smoke
   # expect cds_phase2_smoke2/ with 2 genomes
   bash submit/p0a/run_phase2_extract.sh
   # or: sbatch submit/p0a/run_phase2_extract.sh
   ```
3. Hand back: `cds_metadata.tsv` row counts + `genomes=150` + paths under `PHASE2_CDS_DIR`

## Done — CDS extract (LRC)

- [x] `cds_rows=575500 eligible=562550 genomes=150` under `phase0/cds_phase2/`

## Next — broad labels + identity

```bash
export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2
sbatch submit/p0a/run_phase2_labels_identity.sh
# or interactive: bash submit/p0a/run_phase2_labels_identity.sh
```

Hand back: `with_broad_label=… with_cluster_70=…` and paths under `labels_phase2/` + `identity_phase2/`.

## Done — labels + identity (LRC)

- [x] Job 24058264 COMPLETED (~6 min)
- [x] `with_broad_label=575500 with_cluster_70=562550`
- [x] `identity_phase2/` 90/70/50 + `labels_phase2/broad_labels.tsv`

## Next — diamond-dev

```bash
export PHASE2_CDS_DIR=/global/scratch/users/awang5/genomeocean-moe-j/phase0/cds_phase2
bash submit/p0a/run_phase2_diamond_dev.sh --smoke   # optional 2-genome check
sbatch submit/p0a/run_phase2_diamond_dev.sh
```

Hand back: `queries=… gap≈… abstain=… postmask_shortfall=…` from the job log.

## Then on LRC (order)

| Stage | Purpose | Notes |
|-------|---------|--------|
| CDS extract | panel genomes | done: `cds_phase2/` |
| labels + identity | broad labels + MMseqs 90/70/50 | done |
| `diamond-dev` | DIAMOND on development queries | `run_phase2_diamond_dev.sh` |
| `calibrate` | selective thresholds | development only; freeze `gap_rule_sha256` |
| `moe-gap-dev` | retrieval `F7_pca20` on **DIAMOND gaps only** | one locked view |
| `hidden-dev` | GO final-hidden strand-corrected mean on gaps | |
| `proteinlm-ref` | ESM-2 mean pool on same gaps | reference only |
| `evaluate-dev` + `attach-gap-gate` | metrics + `gap_gate` | |
| lock thresholds → confirmation one-shot | never retune | |
| `diamond-confirm` / `moe-gap-confirm` / `hidden-confirm` | sealed 75 | |
| return JSON/TSV to Dori | coder writes **coder's summary** | |

## Env hints

```bash
# On LRC, after sync:
export PYTHON=python3.11   # or phase1c-venv
# Example later:
# PHASE2_STAGES=calibrate,evaluate-dev,attach-gap-gate \
# PHASE2_DEV_PREDICTIONS=... PHASE2_EVAL_JSON=... \
# bash submit/p0a/run_phase2_coverage_annotator.sh
```

## Return to coder when a stage finishes

Prefer: prediction TSVs + eval JSON + any SLURM logs. Coder will write **coder's summaries**; do not edit Pass/Fail wording on LRC.
