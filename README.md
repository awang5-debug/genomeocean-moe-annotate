# GenomeOcean-MoE

Studying whether Mixture-of-Experts (MoE) is a viable architecture for genomic foundation models — and whether expert routing develops biologically meaningful specialization.

## Internship handoff (retrieval annotator) — start here

On branch **`retrieval-based-pipeline-awang`**, the summer internship work is a **retrieval-based CDS annotator** (Phase 0–2), not the training scripts below.

| Doc | Purpose |
|-----|---------|
| [`HANDOVER.md`](HANDOVER.md) | Transfer checklist (pack LRC → Drive, cleanup) |
| [`team_reviews/handover/PROJECT_FULL_REPORT.md`](team_reviews/handover/PROJECT_FULL_REPORT.md) | Full narrative, script catalog, data dictionary |
| [`team_reviews/handover/DATA_STATUS.md`](team_reviews/handover/DATA_STATUS.md) | Dori vs LRC data gaps |

**Restore data:** clone this branch first, then untar the LRC `leann_handover_*` archives into the clone (see `HANDOVER.md` §4.1). Large features/FASTA are **not** on GitHub.

---

**Base model**: [DOEJGI/GenomeOcean-100M](https://huggingface.co/DOEJGI/GenomeOcean-100M) (Mistral-architecture, metagenomic pretraining)
**MoE architecture**: Mixtral-style, 12 layers, 768 hidden, 8 experts, top-2 routing (~714M total, ~205M active per token)

## Models

| Model | Init | LR | Active / Total | Results dir |
|-------|------|----|----------------|-------------|
| MoE-Upcycled | GO-100M (drop-upcycle, p=0.5) | 5e-5 | 205M / 714M | `main/` |
| MoE-Scratch | random | 4e-4 | 205M / 714M | `main/` |
| MoE-Upcycled (LR-matched) | GO-100M (drop-upcycle, p=0.5) | 4e-4 | 205M / 714M | `lr_match/` |
| GO-100M / 500M / 4B | published baselines | — | — | `baselines/` |

`main/` is the canonical comparison (upcycled vs scratch under matched data/schedule); `lr_match/` is the LR-matched upcycled variant used for the routing-fingerprint clustering analysis.

## Setup

All GPU workloads run inside the NeMo container via Apptainer/Singularity:

```bash
nemo_25.09.sif   # NVIDIA NeMo v2, Megatron-Core, PyTorch, transformers, pyrodigal, ESMFold, scikit-learn, wandb
srun apptainer exec --nv --bind /global/scratch/users/junhohong2028 nemo_25.09.sif python <script>
```

- **Training data**: `/global/scratch/users/junhohong2028/data_1024/forward/genome_1024` (Megatron-format, 1024-token context, prokaryotic metagenomic assemblies)
- **Tokenizer**: `DOEJGI/GenomeOcean-4B` (BPE, vocab 4096, ~4.89 bp/token)
- **Reference genomes**: `data/reference_genomes/` (PGAP-annotated, for specialization analysis)
- **Checkpoints / training outputs**: under `../genomeocean_moe/` (HuggingFace + Megatron-Core formats)

## Repository structure

```
genomeocean-moe/
├── train.py                # NeMo v2 + Megatron-Core training
├── upcycle.py              # dense → MoE conversion (drop-upcycling)
├── configs/                # config_100m_moe.yaml, config_100m_dense.yaml, hf_config_100m.json
├── eval/                   # GPU/data-heavy evaluations (run under SLURM + container)
├── scripts/                # post-hoc analysis & figure generation (CPU)
├── submit/                 # SLURM submission wrappers
└── experiments/results/
    ├── baselines/          # published GO-100M/500M/4B evals
    ├── main/               # MoE-Upcycled (5e-5) + MoE-Scratch — RQ1 + annotation track
    ├── lr_match/           # MoE-Upcycled (4e-4) — RQ2 routing-fingerprint clustering
    └── old/                # superseded pilots (provenance; gitignored)
```

Large/regenerable artifacts (`*.npz`, figures, eggNOG raw, per-gene cluster maps, logs) and the `old/` pilots are kept on disk but gitignored. Research notes and the paper are maintained locally and not part of this repo.

## Usage

All commands run from the repo root; GPU/CPU compute goes through SLURM.

```bash
# 1. Upcycle (dense → MoE)
sbatch submit/upcycle.sh dropout05 0.5

# 2. Train
sbatch submit/train.sh dropout05          # MoE-Upcycled (lr 5e-5)
sbatch submit/train.sh scratch            # MoE-Scratch (lr 4e-4)
sbatch submit/train.sh dropout05 resume   # resume

# 3. Evaluate (universal wrapper; "dense"/"moe" run validation loss)
sbatch submit/eval.sh dense                                          # val loss (dense GO-100M)
sbatch submit/eval.sh moe   <checkpoint> [config]                    # val loss (MoE)
sbatch submit/eval.sh throughput <dense|moe> [checkpoint]            # tokens/sec + efficiency
sbatch submit/eval.sh experts    <checkpoint> [config]               # expert utilization / load balance
sbatch submit/eval.sh downstream      <dense|moe> <model> <name> [config]   # GUE benchmark
sbatch submit/eval.sh downstream-prok <dense|moe> <model> <name> [config]   # Prokaryotic Gener Tasks
sbatch submit/eval.sh downstream-routing <checkpoint> <name> [config]       # routing-channel probes
sbatch submit/eval.sh propose-fold    <dense|moe> <model> <name> [config]   # DNA → ORF → ESMFold → pLDDT
sbatch submit/eval.sh ablation <checkpoint> <label> [config] [conditions]   # causal expert ablation

# 4. Expert specialization (annotation track) and routing-fingerprint clustering
sbatch submit/specialization.sh <mode> <ckpt> <name>
sbatch submit/rfp_rc.sh <ckpt> <name>      # per-gene routing fingerprints (strand-corrected)
sbatch submit/cluster.sh ...               # CLR → UMAP → Leiden clustering (CPU, lr7)
sbatch submit/eggnog_annotate.sh           # eggNOG-mapper annotation
sbatch submit/cluster_enrichment.sh        # COG/Pfam/KEGG per-cluster enrichment
```

## Architecture

| Parameter | Value |
|-----------|-------|
| Layers / hidden / heads | 12 / 768 / 8 |
| FFN hidden (per expert) | 3072 (SwiGLU) |
| Experts / top-k | 8 / 2 |
| Total / active params | ~714M / ~205M |
| Position / norm | RoPE (θ=1e6) / RMSNorm |
| Vocab | 4096 (BPE) |
| Training | 50K steps, ~52B tokens, 4× H200, BF16, AdamW, cosine LR |

## Key results

Reported numbers live in `experiments/results/{baselines,main,lr_match}/`.

**RQ1 — competitiveness**

| Model | Val loss | Throughput (tok/s, bs512 H200) | GUE mean MCC | Prok mean MCC | Propose-fold mean pLDDT |
|-------|---------:|-------------------------------:|-------------:|--------------:|------------------------:|
| GO-4B | 5.437 | — | — | — | — |
| MoE-Upcycled (4e-4) | 5.497 | 573K | — | — | — |
| MoE-Upcycled (5e-5) | 5.629 | 573K | 0.490 | 0.825 | 56.9 |
| MoE-Scratch | 5.662 | 572K | 0.514 | 0.823 | 57.6 |
| GO-500M | 5.732 | 307K | 0.550 | 0.886 | 58.1 |
| GO-100M | 6.072 | 907K | 0.510 | 0.847 | 54.2 |

MoE models reach **1.87×** GO-500M throughput at 2.6× fewer active params; the LR-matched upcycled model approaches GO-4B val loss with ~20× fewer active params.

**RQ2 — expert specialization**

- Annotation-based enrichment: upcycled routing develops a causal tRNA detector (L7 E7, log₂ ≈ +3.7, confirmed by ablation); scratch's enrichment-identified detector fails the causal test.
- Routing-fingerprint classification predicts functional class on held-out genomes from routing alone (XGBoost macro F1 = 0.665, LR-matched model), with **zero** functional-label supervision.
- Clustering 96-d routing fingerprints (CLR → UMAP-15D → Leiden γ=0.10) yields 24 clusters that separate non-coding RNAs and 6 interpretable CDS functional groups; the MoE encodes **function in its router and taxonomy in its hidden state**.

## WandB

Training logs to Weights & Biases. Set your entity via the `WANDB_ENTITY` environment variable and the project via `--wandb-project` in `submit/train.sh` (the API key is read from `WANDB_API_KEY`).
