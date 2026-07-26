# GenomeOcean MoE — retrieval annotator (internship branch)

**Branch:** `retrieval-based-pipeline-awang`  
**Org repo (upstream):** https://github.com/jgi-genomeocean/genomeocean-moe-j  
**Personal fork (LeAnn durable code copy):** https://github.com/awang5-debug/genomeocean-moe-annotate  
**Intern:** Anthony Wang (`awang5` / GitHub `awang5-debug`)  
**Continuation:** LeAnn Lindsey (confirm LBL + GitHub usernames)

This branch’s summer work is a **MoE-based retrieval CDS annotator**.  
Composition (`BC3_aa`) and DIAMOND/BLAST are **baselines / diagnostics** MoE must eventually beat — not the long-term product to ship.

**Fork setup:** org forking is disabled — use a personal empty repo + push. See [`team_reviews/handover/GITHUB_PERSONAL_FORK.md`](team_reviews/handover/GITHUB_PERSONAL_FORK.md).

---

## Start here (LeAnn)

| Priority | Doc | What it is |
|----------|-----|------------|
| **1** | [`team_reviews/2026-07-25_moe_handover_summary_for_leann_standalone.html`](team_reviews/2026-07-25_moe_handover_summary_for_leann_standalone.html) | **Single-file HTML** (figures embedded) |
| **1b** | [`…_for_leann.html`](team_reviews/2026-07-25_moe_handover_summary_for_leann.html) + [`conclusion_figures/`](team_reviews/conclusion_figures/) | Same summary if you prefer separate PNGs |
| **2** | [`HANDOVER.md`](HANDOVER.md) | Drive pack checklist, restore instructions, cleanup |
| **3** | [`team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md`](team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md) | Full scientific closeout (MoE-primary) |
| **4** | [`team_reviews/artifacts/`](team_reviews/artifacts/) | Sealed small JSON/MD numbers |
| **5** | [`team_reviews/handover/PROJECT_FULL_REPORT.md`](team_reviews/handover/PROJECT_FULL_REPORT.md) | Script / data catalog |

**Figures for the HTML:** keep [`team_reviews/conclusion_figures/`](team_reviews/conclusion_figures/) next to the HTML (relative paths).

```bash
cd team_reviews
# macOS: open 2026-07-25_moe_handover_summary_for_leann.html
# Linux: xdg-open 2026-07-25_moe_handover_summary_for_leann.html
```

---

## Where the data live (important)

| Source | Role | Durable after internship? |
|--------|------|---------------------------|
| **This GitHub branch** | Code, docs, sealed small artifacts, talks/posters metadata | **Yes** |
| **Google Drive pack** `leann_handover_<stamp>/` | Large MoE features, CDS, DIAMOND, HMMER labels (`00`–`05` tarballs) | **Yes — primary data handoff** |
| Anthony’s LRC scratch `/global/scratch/users/awang5/...` | Former compute workspace | **No — will be cleaned / deleted** |

**Do not bookmark LRC absolute paths.** After cleanup they will not work.  
Restore data by: clone this branch → download Drive tarballs → untar at **repo root**. Paths inside the pack are **relative** (`phase0/features/`, `phase0/cds_phase2/`, …).

Details: [`HANDOVER.md`](HANDOVER.md) §4.

---

## Framing (one screen)

| Item | Position |
|------|----------|
| Goal | MoE retrieval annotator that beats `BC3_aa` and DIAMOND/BLAST |
| This summer | Frozen MoE routing + kNN **did not** clear that bar |
| `DIAMOND_BC3` “Pass” | **Scoreboard** (homology+composition strength), not success of the MoE project |
| MoE as default gap filler | **Not authorized** (harm ≫ help) |
| Next | Improve MoE (hidden reps, family endpoints, fine-tune/probes, …) — see HTML Fig 5 |

---

## Repo layout (this branch)

```
genomeocean-moe-j/
├── README.md                 ← you are here
├── HANDOVER.md               ← Drive pack + restore + cleanup
├── seal.md                   ← deprecated pointer → team_reviews/artifacts/
├── phase0/                   ← retrieval pipeline (p0a scripts, lib, tests, schemas)
│   ├── p0a/                  ← numbered pipeline stages
│   ├── lib/                  ← shared library
│   ├── schemas/              ← contracts
│   ├── tests/
│   └── README.md
├── submit/p0a/               ← SLURM wrappers + package_leann_handover.sh
├── team_reviews/             ← reviews, seals, HTML handoff, figures
│   ├── README.md             ← index of team_reviews
│   ├── conclusion_figures/   ← MoE closeout figures (PNG/PDF/SVG)
│   ├── artifacts/            ← sealed small results
│   └── handover/             ← full report + data status
├── train.py / upcycle.py     ← MoE *training* heritage (separate from Phase0–2 annotator)
├── configs/ eval/ scripts/ experiments/
└── submit/                   ← training/eval SLURM (heritage)
```

Large regenerable matrices (`*.npy`, full CDS panels, DIAMOND DBs) are **gitignored** and live in the Drive pack.

---

## Quick clone (prefer personal fork)

```bash
git clone -b retrieval-based-pipeline-awang https://github.com/awang5-debug/genomeocean-moe-annotate.git
cd genomeocean-moe-annotate
```

Org upstream (optional): `https://github.com/jgi-genomeocean/genomeocean-moe-j`  
Then place Drive tarballs and untar at repo root (see `HANDOVER.md`).

---

## MoE training heritage (below)

The files below this line document the **original MoE training / specialization** project that this repo also hosts. The internship retrieval work above is the handoff LeAnn needs first.

**Base model**: [DOEJGI/GenomeOcean-100M](https://huggingface.co/DOEJGI/GenomeOcean-100M)  
**MoE**: Mixtral-style, 12 layers, 768 hidden, 8 experts, top-2 (~714M total, ~205M active)

### Setup (training)

GPU workloads use the NeMo container via Apptainer/Singularity. Training data and checkpoints historically lived under LRC paths belonging to the training owners — ask the GenomeOcean team for current locations; do not assume Anthony’s scratch.

### Training commands (heritage)

```bash
sbatch submit/upcycle.sh dropout05 0.5
sbatch submit/train.sh dropout05
sbatch submit/eval.sh moe <checkpoint> [config]
```

See `train.py`, `upcycle.py`, `configs/`, and `submit/` for details.
