# Internship handover — GenomeOcean MoE retrieval annotator

**Intern:** Anthony Wang (`awang5` / GitHub `awang5-debug`)  
**Branch:** `retrieval-based-pipeline-awang`  
**Org upstream:** https://github.com/jgi-genomeocean/genomeocean-moe-j  
**Personal fork (durable for LeAnn):** https://github.com/awang5-debug/genomeocean-moe-annotate  
**Continuation:** LeAnn Lindsey (confirm LBL + GitHub usernames)  
**Fork checklist:** org forking disabled — personal empty repo + push. See [`team_reviews/handover/GITHUB_PERSONAL_FORK.md`](team_reviews/handover/GITHUB_PERSONAL_FORK.md)

**Readable summary + figures:**  
[`team_reviews/2026-07-25_moe_handover_summary_for_leann_standalone.html`](team_reviews/2026-07-25_moe_handover_summary_for_leann_standalone.html) (embedded figures)  
or [`…_for_leann.html`](team_reviews/2026-07-25_moe_handover_summary_for_leann.html) + [`conclusion_figures/`](team_reviews/conclusion_figures/)

---

## 0. Paths policy (read first)

| Source | Use for | After Anthony leaves |
|--------|---------|----------------------|
| **GitHub** (this branch) | Code, docs, sealed small artifacts | **Durable** |
| **Google Drive** `leann_handover_<stamp>/` | Large features / CDS / DIAMOND / HMMER | **Durable — primary data handoff** |
| Anthony’s LRC `/global/scratch/users/awang5/...` | Former compute only | **Will be cleaned — do not depend on these paths** |

Give LeAnn:

1. Personal fork URL + branch: https://github.com/awang5-debug/genomeocean-moe-annotate · `retrieval-based-pipeline-awang`  
2. Google Drive link to the **entire** `leann_handover_<stamp>/` folder  
3. Standalone HTML path (or HTML + `conclusion_figures/`)  

See [`GITHUB_PERSONAL_FORK.md`](team_reviews/handover/GITHUB_PERSONAL_FORK.md) for fork/collaborator steps.

Inside the Drive pack, all science paths are **relative to the repo root** after untar, e.g.:

- `phase0/features/F1.npy` …  
- `phase0/cds_phase2/`  
- `phase0/labels_phase2/`  
- `phase0/diamond_phase2/`  
- `team_reviews/artifacts/`

---

## 1. Scientific framing (not a DIAMOND-product ship)

| Item | Status |
|------|--------|
| Lasting goal | **MoE-based** retrieval annotator that beats `BC3_aa` and DIAMOND/BLAST |
| This summer | Frozen MoE routing + kNN **did not** clear that bar |
| `DIAMOND_BC3` calibration seal | **Scoreboard** for baselines — not the project’s success condition |
| MoE as default gap filler | **No** |
| Workstream C | Closed: **`mixed_recovery`** |

Full narrative: [`team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md`](team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md)  
Sealed numbers: [`team_reviews/artifacts/`](team_reviews/artifacts/) (root [`seal.md`](seal.md) is a deprecated pointer)

---

## 2. Presentations / posters

| Asset | Path |
|-------|------|
| Final talk (canonical PPTX) | [`team_reviews/final presentation (2).pptx`](team_reviews/final%20presentation%20(2).pptx) |
| Final talk PDF | [`team_reviews/final presentation.pdf`](team_reviews/final%20presentation.pdf) |
| Poster PPTX / PDF | [`team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx`](team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx), [`JGI_poster_genomeocean_moe.pdf`](team_reviews/JGI_poster_genomeocean_moe.pdf) |
| Closeout figures | [`team_reviews/conclusion_figures/`](team_reviews/conclusion_figures/) |
| Poster figure assets | [`team_reviews/poster_assets/`](team_reviews/poster_assets/) |

More: [`team_reviews/README.md`](team_reviews/README.md)

---

## 3. Source code

| Item | Location |
|------|----------|
| Pipeline | `phase0/p0a/`, `phase0/lib/`, `phase0/schemas/`, `phase0/tests/` |
| SLURM | `submit/p0a/` |
| Packer | `submit/p0a/package_leann_handover.sh` |
| Operator notes | `phase0/README.md` |

```bash
git clone -b retrieval-based-pipeline-awang https://github.com/awang5-debug/genomeocean-moe-annotate.git
cd genomeocean-moe-annotate
```

---

## 4. Large data — Google Drive pack (required)

### 4.1 What GitHub does *not* hold

MoE `F*.npy`, Phase2 CDS/labels/DIAMOND, HMMER domtbls, genomes — **Drive only** (gitignored).

### 4.2 Pack contents (relative paths after untar)

Upload the whole folder `leann_handover_<stamp>/` to Drive:

| File | Relative contents |
|------|-------------------|
| `README_START_HERE.md` | Pack-time index |
| `00_docs_talks_figures.tar.gz` | Docs, talks, `team_reviews/` |
| `01_cds_sequences_labels_splits.tar.gz` | CDS / labels / splits / identity |
| `02_moe_and_baseline_features.tar.gz` | MoE `F*` + BC baselines |
| `03_retrieval_metrics_and_reports.tar.gz` | Metrics / reports |
| `04_phase2_diamond_gap_product.tar.gz` | Phase2 DIAMOND / gaps |
| `05_hmmer_pfam_labels.tar.gz` | HMMER + family labels |
| `INVENTORY.txt` / `CHECKSUMS.sha256` | Manifest |

### 4.3 Restore (LeAnn)

1. Clone/checkout this branch (above).  
2. Download the Drive folder.  
3. From **repo root**, untar each archive (they expand into `phase0/…`).  
4. Confirm `phase0/features/F1.npy` (and siblings) exist.  
5. Read `INVENTORY.txt` for any `MISSING_CRITICAL`.

### 4.4 Packing (operator — before LRC cleanup)

Run **once** on whatever host still has the gold tree, then upload to Drive and **verify LeAnn can download** before deleting scratch:

```bash
# wherever the full phase0 tree currently lives
git pull origin retrieval-based-pipeline-awang
DRY_RUN=1 bash submit/p0a/package_leann_handover.sh
INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
```

Output: `phase0/archive/leann_handover_<stamp>/` → **entire folder to Google Drive**.

---

## 5. Reproducing results

Cheap: sealed metrics in `team_reviews/artifacts/` + `python -m unittest discover -s phase0/tests -q`  
Expensive: needs Drive-restored features; see `phase0/README.md` and `submit/p0a/`.

HMMER Phase2 labels are already complete (see `artifacts/phase2_hmmer_labels_lrc.*`); do not re-run unless regenerating.

---

## 6. Transfer checklist (no LRC path dependency)

1. [ ] Push latest `retrieval-based-pipeline-awang` to GitHub  
2. [ ] Full Drive pack uploaded; `INVENTORY` clean / explained  
3. [ ] LeAnn confirms she can **download and untar** into a clone  
4. [ ] Send: repo URL + branch, Drive link, HTML summary path, this `HANDOVER.md`  
5. [ ] Only then: clean Anthony’s LRC/Dori scratch  

**Optional** (only if her account exists *and* you still have scratch before cleanup): copy archive into her space. Prefer Drive so cleanup cannot strand her.

---

## 7. Cleanup (Anthony — after LeAnn confirms Drive)

Safe to delete after confirmation: logs, `__pycache__`, `.scratch` intermediates, working trees duplicated in the Drive pack.  
Do **not** delete until she replies that the Drive pack restores cleanly.

---

## 8. Doc map

| Topic | Start here |
|-------|------------|
| HTML + figures | `team_reviews/2026-07-25_moe_handover_summary_for_leann.html` |
| Scientific closeout | `team_reviews/2026-07-25_internship_project_conclusion_for_reviewer.md` |
| Artifact index | `team_reviews/artifacts/README.md` |
| Script catalog | `team_reviews/handover/PROJECT_FULL_REPORT.md` |
| Data status | `team_reviews/handover/DATA_STATUS.md` |

---

## 9. Contacts

| Role | Who |
|------|-----|
| Continuation | LeAnn Lindsey — confirm username |
| Repo | `jgi-genomeocean/genomeocean-moe-j` · `retrieval-based-pipeline-awang` |

*Handoff is GitHub + Google Drive. Absolute LRC paths under `awang5` are not part of the durable deliverable.*
