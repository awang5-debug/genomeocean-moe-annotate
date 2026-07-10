# Phase 0 — MoE-Upcycled Retrieval-Based Functional Annotation

This directory implements Phase 0 of the retrieval-based annotation prototype.
It is the *reference implementation* of the two plans committed to this
branch:

- `../Final Plan- MoE-Upcycled Retrieval-Based Functional Annotation of DNA Sequences.pdf`
- `../Final_Phase0_MoE_Annotation_Plan.pdf`

## Layout

```
phase0/
├── README.md                     (this file)
├── schemas/                      Data-model contracts (19 markdown docs)
├── lib/                          Reusable stdlib-only utilities
├── p0a/                          P0-A scripts + env.sh + run_p0a.sh
├── tests/                        Schema guardrails
├── data/                         Committed manifests + tool audits
├── genomes/                      Raw FASTA + GFF3 (gitignored)
├── cds/                          Extractor outputs (gitignored)
├── identity/                     MMseqs2 cluster TSVs (gitignored)
└── splits/                       Split assignment TSVs (gitignored)

submit/p0a/                       LRC Slurm wrappers
├── run_pipeline.sh               Full CPU pipeline (sbatch)
├── run_identity.sh               Identity clustering only (sbatch)
├── run_moe_smoke.sh              P0-A smoke: 120 entities → F1 (sbatch)
├── run_moe_extract_genome.sh     One genome per array task (sbatch --array=0-19)
├── run_moe_merge_f1.sh           Merge shards → F1.npy + F2.npy (CPU)
├── run_eval.sh                   Atlas + retrieval + report (CPU)
├── run_eval_sweep.sh             Full eval sweep + presentation_summary.md
├── run_annotate.sh               Hybrid retrieval + kNN annotator
├── run_overnight.sh              Overnight: hybrid matrix + annotator + top-k
├── run_validation.sh             Audit overnight/sweep results (~1 min)
├── run_head_to_head.sh           Controlled singles+hybrid + per-category (~1 hr)
├── run_moe_merge_features.sh     Merge shards → F1–F7 + feature_manifest (CPU)
├── run_moe_eval_native.sh          MoE-only retrieval sweep F1–F7 (~1 hr)
├── run_annotate_moe.sh           MoE kNN annotator (F7 default, no baselines)
└── backup_p0a_bundle.sh          Tarball CDS + F1/F2 + labels + results (LRC only)
```

## Running on LRC (recommended)

All CPU steps run on Lawrencium. Clone the repo to scratch, copy or symlink
the 20-genome FASTA/GFF3 into `phase0/genomes/`, then:

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j   # your clone path
git checkout retrieval-based-pipeline-awang
git pull

# One-time: ensure mmseqs is in PATH
#   ln -s /path/to/mmseqs ~/bin/mmseqs
# One-time: python with numpy
#   module load python/3.11.0-2iadih5
#   pip install --user numpy

# Full pipeline (~5 min CPU on 68k CDSs)
sbatch submit/p0a/run_pipeline.sh

# Or step-by-step on a login node:
source phase0/p0a/env.sh
bash phase0/p0a/run_p0a.sh --steps manifest,extract,identity,splits,test

# Identity clustering only (if extract already done):
sbatch submit/p0a/run_identity.sh
```

### Environment variables (`phase0/p0a/env.sh`)

| Variable | Default | Purpose |
|----------|---------|---------|
| `REPO_DIR` | auto-detected from script location | Repo root |
| `PYTHON` | `python3.11` via module, else best available | Interpreter |
| `PHASE0_PHASE` | `P0-A` | Split size targets (`P0-A` / `P0-B` / `P0-C`) |
| `PHASE0_SEED` | `0` | RNG seed (recorded in all provenance JSONs) |
| `PHASE0_THREADS` | `8` (or `$SLURM_CPUS_PER_TASK`) | MMseqs2 threads |

Override before sourcing if needed:
```bash
export REPO_DIR=/global/scratch/users/awang5/genomeocean-moe-j
export PHASE0_THREADS=16
source phase0/p0a/env.sh
```

### Pipeline steps

| Step | Script | Needs | Output |
|------|--------|-------|--------|
| manifest | `00_build_genomes_manifest.py` | FASTA + GFF | `data/genomes_manifest.tsv` |
| extract | `01_extract_cds.py` | manifest + genomes | `cds/cds_metadata.tsv` + FASTAs |
| vectors | `01b_compute_cds_vectors.py` | numpy | `cds/cds_vectors.npz` |
| identity | `04_identity_clusters.py` | mmseqs | `identity/identity_clusters_{90,70,50}.tsv` |
| splits | `05_splits.py` | metadata (+ identity optional) | `splits/splits_*.tsv` + updated metadata |
| test | `tests/test_schema_columns.py` | — | exit 0 if schema ↔ code match |

Typical P0-A smoke output (20 genomes):

```
70120 CDS rows (68635 eligible)
splits_random: atlas=44613 calibration=10295 query=13727 excluded=1485
identity 90%: 67290 clusters
```

## Split sizing

| Phase | Atlas | Calibration | Query | Notes |
|-------|-------|-------------|-------|-------|
| P0-A | 65% eligible | 15% | 20% | Smoke test; proportional |
| P0-B | 16,000 | 5,000 | 5,000 | Plan §7 midpoints; capped at pool |
| P0-C | 40,000 | 12,000 | 12,000 | Robustness sweep |

Leave-genome holds out 4 genomes (query-only); leave-genus holds out 4 genera.
Both are deterministic given `--seed`.

## Prerequisites on LRC

Run the tool audit after login:

```bash
bash phase0/p0a/audit_tools.sh
bash phase0/p0a/audit_tools.sh --json > phase0/data/tools_audit_lrc.json
```

Minimum for the CPU pipeline:

- Python 3.9+ (`module load python/3.11.0-2iadih5`)
- numpy (for vectors step only: `pip install --user numpy`)
- MMseqs2 (for identity step: install or symlink to `~/bin/mmseqs`)
- DIAMOND 2.x (for future label step; optional for P0-A CPU pipeline)

See `phase0/data/tools_audit.md` for the full tool matrix and install notes.

## Eligibility criteria (§7)

The extractor emits **every** CDS but marks each with an `eligible` flag.
Ineligible rows always get `split=excluded, split_reason=ineligible`.

| Flag | Excludes from `eligible=True` if... |
|------|---------------------------------------|
| `pseudogene_flag` | Annotated pseudogene |
| `partial_flag` | `partial=true` or `nt_length % 3 != 0` |
| `internal_stop_flag` | Internal stop in translation |
| `nonstandard_code_flag` | `transl_table != 11` |
| — | `aa_length < 33` or `ambiguous_frac > 0.01` |

## MoE routing features (GPU on LRC)

Prerequisites: `cds_metadata.tsv`, genomes, checkpoint at
`/global/scratch/users/junhohong2028/genomeocean_moe/...`, container at
`.../genomeocean_moe/nemo_25.09.sif` (underscore path).

```bash
export MOE_CHECKPOINT=.../step-step=49999
export NEMO_SIF=.../genomeocean_moe/nemo_25.09.sif

# P0-A smoke (120 entities, ~2 hr, 1 GPU)
sbatch --partition=es0 --gres=gpu:GRTX2080TI:1 submit/p0a/run_moe_smoke.sh

# P0-B F1 all genes (~2 hr wall with 20 parallel GPUs, or ~2 hr on 1 GPU)
ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
sbatch --dependency=afterok:${ARRAY} submit/p0a/run_moe_merge_f1.sh
```

Extraction scans **whole contigs** then aggregates per gene — runtime scales with
genome size, not CDS count. **F3–F5 and F7** are computed during extraction (GPU)
and merge (CPU). **F9 windows** and **F10 likelihood** are not yet implemented;
F2 (CLR) is computed CPU-side from F1 after merge.

### MoE-native path (prototype default)

After F1/F2 exist, **re-run GPU extraction** once with updated
`eval/eval_routing_fingerprint.py` to populate F3–F5, then:

```bash
# Re-extract all genomes (overwrites shards with F1+F3+F4+F5)
ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
sbatch --dependency=afterok:${ARRAY} submit/p0a/run_moe_merge_features.sh

# MoE-only eval + PRIMARY_VIEW recommendation
sbatch submit/p0a/run_moe_eval_native.sh
cat phase0/reports/moe_native_summary.md

# MoE kNN annotator (F7 if available, else F2)
sbatch submit/p0a/run_annotate_moe.sh
```

Composition baselines (BC2/BC3/BC4) remain available via `run_head_to_head.sh`
for **gate checks only** — not for the MoE annotator prototype.

## Retrieval evaluation (CPU on LRC)

After F1/F2 are built:

```bash
bash submit/p0a/run_eval.sh
# Full presentation sweep (genus + broad, leave-genus, all identity levels):
sbatch submit/p0a/run_eval_sweep.sh
cat phase0/reports/presentation_summary.md
```

Compares MoE **F1** (routing) and **F2** (CLR) vs composition baselines (codon / aa / tetra)
with same-label retrieval@10 on genus or broad_function labels.

## Archiving gold outputs (LRC scratch, not GitHub)

Large artifacts (`cds/`, `features/`, `reports/`) are gitignored. After a good
run, snapshot the essentials so a new repo clone or direction change does not
require re-running GPU extraction:

```bash
bash submit/p0a/backup_p0a_bundle.sh
# optional: include per-genome routing shards (large)
bash submit/p0a/backup_p0a_bundle.sh --with-shards
```

Default output: `phase0/archive/p0a_gold_YYYYMMDD_HHMMSS.tar.gz`

Restore: `tar -xzf p0a_gold_....tar.gz -C /path/to/genomeocean-moe-j`

## Annotator prototype (hybrid retrieval + voting)

```bash
sbatch submit/p0a/run_annotate.sh
```

Writes hybrid retrieval metrics (`F2+BC3_aa` fused similarity) and per-query
broad-label predictions under `phase0/annotations/`.

## Overnight batch (hybrid matrix + annotator + top-k export)

```bash
sbatch submit/p0a/run_overnight.sh
cat phase0/reports/overnight_summary.md
```

Runs ~2–4 hours: tests multiple fusion combos on random + leave-genus splits,
trains prototype annotators, exports neighbor tables, refreshes gold archive.

## Validate results before decisions

After overnight or sweep runs, **audit before interpreting**:

```bash
# Fast audit (~1 min): duplicates, single-vs-hybrid, leave_genus sanity, annotator consistency
sbatch submit/p0a/run_validation.sh
cat phase0/reports/validation_report.md

# Controlled head-to-head + per-category hybrid (~30–60 min)
sbatch submit/p0a/run_head_to_head.sh
```

Scripts: `16_validate_results.py`, `17_per_category_hybrid.py`.

## What's not yet implemented

- `02_traditional_labels.py` — **implemented**; HMMER + Pfam-A on LRC (`submit/p0a/run_traditional_labels.sh`); writes `domain_architecture.tsv`
- **Phase 1** pooling ablations, family labels, annotator v2 — see `phase0/reports/phase1_preregistration.md`
- **Multi-domain** labels + retrieval eval — `04b_assign_multidomain_labels.py`, `09_multidomain_retrieval.py`, `submit/p0a/run_multidomain_*.sh`
- Decision gates (`phase0_gates.tsv`) and full `metrics_dashboard.tsv` (§23)

## Provenance

Every output has a sibling `*.provenance.json` with UTC timestamp, git commit,
input SHA-256s, and CLI args. The split step also records holdout genome/genus
selections in `splits/splits.provenance.json`.
