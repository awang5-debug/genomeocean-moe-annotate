# Internship handover — GenomeOcean MoE retrieval annotator

**Intern:** Anthony Wang (`awang5`)  
**Branch:** `retrieval-based-pipeline-awang`  
**Repo:** https://github.com/jgi-genomeocean/genomeocean-moe-j  
**Primary science contact for continuation:** LeAnn Lindsey (JGI) — confirm LBL username before ACLs  
**Hosts:**
- **Dori (code + docs):** `/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j`
- **LRC (compute + expensive artifacts):** `/global/scratch/users/awang5/genomeocean-moe-j`

This document is the **transfer checklist** (what to pack, where it goes, what to delete).

**Full narrative + script/data catalog:** [`team_reviews/handover/PROJECT_FULL_REPORT.md`](team_reviews/handover/PROJECT_FULL_REPORT.md)  
**Dori vs LRC data status:** [`team_reviews/handover/DATA_STATUS.md`](team_reviews/handover/DATA_STATUS.md)

---

## 1. Locked product conclusion (read first)

| Decision | Status |
|----------|--------|
| Product Pass | **`DIAMOND_BC3`** (selective DIAMOND + BC3 gap fill) |
| MoE as default gap filler | **No** |
| MoE product Pass / `DIAMOND_MoE_BC3` | **Not authorized** |
| Workstream C (BLAST ceiling on DIAMOND gaps) | Closed: **`mixed_recovery`** — BLAST recovers some gaps; not a MoE substitute |

Seal summary (tracked): [`seal.md`](seal.md)  
Workstream B seal narrative: [`team_reviews/2026-07-21_workstream_b_seal_for_reviewer.md`](team_reviews/2026-07-21_workstream_b_seal_for_reviewer.md)  
Workstream C closeout: [`team_reviews/2026-07-23_blast_gap_ceiling_results_for_reviewer.md`](team_reviews/2026-07-23_blast_gap_ceiling_results_for_reviewer.md)

---

## 2. Presentations, talks, posters

| Asset | Path |
|-------|------|
| Final talk deck (canonical) | [`team_reviews/final presentation (2).pptx`](team_reviews/final%20presentation%20(2).pptx) |
| Final talk PDF | [`team_reviews/final presentation.pdf`](team_reviews/final%20presentation.pdf) |
| 8‑min talk prep / speaker notes | [`team_reviews/2026-07-23_final_talk_prep_reference.md`](team_reviews/2026-07-23_final_talk_prep_reference.md) |
| 15‑min team talk (JGI template) | [`phase0/reports/team_talk_15min_jgi.pptx`](phase0/reports/team_talk_15min_jgi.pptx) |
| 15‑min script | [`phase0/reports/team_talk_15min_script.md`](phase0/reports/team_talk_15min_script.md) |
| Poster PPTX | [`team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx`](team_reviews/JGI_Poster_GenomeOcean_MoE_42x36.pptx) |
| Poster PDF | [`team_reviews/JGI_poster_genomeocean_moe.pdf`](team_reviews/JGI_poster_genomeocean_moe.pdf) |
| Poster briefing | [`team_reviews/poster_presentation_briefing.pdf`](team_reviews/poster_presentation_briefing.pdf) |
| Poster figure assets | [`team_reviews/poster_assets/`](team_reviews/poster_assets/) (if present) |
| Final project report PDF | [`team_reviews/final_project_report.pdf`](team_reviews/final_project_report.pdf) |
| Team status HTML/PPTX | [`phase0/reports/team_status_report.html`](phase0/reports/team_status_report.html), [`.pptx`](phase0/reports/team_status_report.pptx) |
| F9 experiment report | [`phase0/reports/f9_experiment_report.md`](phase0/reports/f9_experiment_report.md) |
| Phase 0 / Phase plans (PDF) | [`Final_Phase0_MoE_Annotation_Plan.pdf`](Final_Phase0_MoE_Annotation_Plan.pdf), [`Final Plan- MoE-Upcycled Retrieval-Based Functional Annotation of DNA Sequences.pdf`](Final%20Plan-%20MoE-Upcycled%20Retrieval-Based%20Functional%20Annotation%20of%20DNA%20Sequences.pdf) |

Figure sources used in talks live under [`phase0/reports/figures/`](phase0/reports/figures/).

---

## 3. Source code

| Item | Location |
|------|----------|
| All internship pipeline code | This repo, branch `retrieval-based-pipeline-awang` |
| Phase 0/1/2 scripts | [`phase0/p0a/`](phase0/p0a/), [`phase0/lib/`](phase0/lib/) |
| SLURM wrappers | [`submit/p0a/`](submit/p0a/) |
| Schemas / contracts | [`phase0/schemas/`](phase0/schemas/) |
| Tests | [`phase0/tests/`](phase0/tests/) |
| Reviewer + tip notes (methods provenance) | [`team_reviews/`](team_reviews/) |
| Compact result artifacts (synced) | [`team_reviews/artifacts/`](team_reviews/artifacts/) |

**Clone / checkout:**

```bash
git clone https://github.com/jgi-genomeocean/genomeocean-moe-j.git
cd genomeocean-moe-j
git checkout retrieval-based-pipeline-awang
git pull origin retrieval-based-pipeline-awang
```

Phase 0 operator README: [`phase0/README.md`](phase0/README.md)  
Root README (MoE training heritage + this branch’s retrieval work): [`README.md`](README.md)

---

## 4. Expensive / hard-to-reproduce data (KEEP)

### 4.0 Status check (2026-07-24) — Dori is NOT complete

| Asset | On Dori home clone? | On LRC scratch? |
|-------|---------------------|-----------------|
| Phase1 CDS metadata + FASTA | Partial (yes) | **Canonical** |
| `cds_vectors.npz` | **No** | Expected on LRC |
| MoE `F1.npy`…`F9.npy` | **No** (only BC* baselines) | **Canonical — required** |
| Phase2 `cds_phase2/`, `labels_phase2/`, `identity_phase2/`, `diamond_phase2/` | **Missing** | **Canonical** |
| Retrieval metrics / hit@k | Partial (some geometry + large top-k) | **Canonical** |
| `team_reviews/artifacts/` sealed JSON/MD | Yes (small) | Synced subset |
| HMMER domtbl / resume | **Missing** | Job `24229657` + salvage |

**Do not treat the Dori clone as the data handoff.** Package from LRC, then upload to Google Drive (large) + commit `github_safe/` to GitHub (small).

### 4.1 Package on LRC → Google Drive / laptop (required)

**Laptop note:** 512 GB free is enough for a full pack (features + optional shards/top-k/Pfam). Prefer Drive upload after download; do **not** push these tarballs to GitHub.

**Restore into a clone (required):** clone/checkout `retrieval-based-pipeline-awang` **first**, then untar each archive at the repo root so paths land under `phase0/…`. Tarballs do **not** include `phase0/p0a` / `submit` source — that comes from git.

On LRC — **dry-run first** (sizes + missing critical files, writes nothing):

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
DRY_RUN=1 bash submit/p0a/package_leann_handover.sh
```

Then pack (recommended full set for LeAnn):

```bash
INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
```

Smaller default (no shards / top-k / genomes / Pfam):

```bash
bash submit/p0a/package_leann_handover.sh
```

**Output folder (clear name):**

`phase0/archive/leann_handover_<stamp>/`

| File | Contents |
|------|----------|
| `README_START_HERE.md` | Human index written at pack time |
| `00_docs_talks_figures.tar.gz` | HANDOVER, full report, talks/posters, figures, `team_reviews/` |
| `01_cds_sequences_labels_splits.tar.gz` | CDS/protein FASTA, metadata, labels, splits, identity |
| `02_moe_and_baseline_features.tar.gz` | MoE `F1`–`F9` + BC baselines (+ shards if requested) |
| `03_retrieval_metrics_and_reports.tar.gz` | hit@k / metrics / reports (top-k if requested) |
| `04_phase2_diamond_gap_product.tar.gz` | Phase2 DIAMOND / gap / retrieval_phase2 |
| `05_hmmer_pfam_labels.tar.gz` | HMMER domtbl + Phase2 family labels |
| `INVENTORY.txt` / `CHECKSUMS.sha256` | Manifest + checksums |
| `github_safe/` | ≤5 MiB files optional for GitHub |

Each tarball contains a `LABEL.txt`. Upload **the whole folder** to Google Drive (or copy to laptop then Drive).

Read `INVENTORY.txt` for `MISSING_CRITICAL` (especially `F1.npy` / `F7.npy` / `cds_phase2`).

### 4.2 GitHub (small results only)

After packaging, from LRC → Dori:

```bash
# on LRC — note the stamp dir from the script output
rsync -avP phase0/archive/leann_handover_<stamp>/github_safe/ \
  awang5@jgi-interactive05.jgi.lbl.gov:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/
```

On Dori:

```bash
cd /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j
git add HANDOVER.md submit/p0a/package_leann_handover.sh team_reviews/artifacts \
  phase0/reports phase0/retrieval phase0/features/feature_manifest.json seal.md
git status
# commit + push only the small files; never add *.npy / *.faa / multi-hundred-MB TSVs
```

Do **not** rely on GitHub for these — they are gitignored. Prefer LRC gold archives + Google Drive + a durable copy LeAnn can read.

### 4.3 Must keep (GPU / multi-day CPU)

| Asset | Why keep | Typical path (LRC) |
|-------|----------|--------------------|
| MoE feature matrices F1–F9 | GPU extract (days) | `phase0/features/*.npy`, `feature_manifest.json` |
| Routing shards (optional) | Re-merge insurance | `phase0/features/shards/` (if present) |
| Phase1 CDS panel | Extract + vectors | `phase0/cds/` |
| Phase2 CDS panel | Larger panel; extract | `phase0/cds_phase2/` |
| Identity clusters | MMseqs wall time | `phase0/identity/`, `phase0/identity_phase2/` |
| DIAMOND DBs + predictions | Build + search cost | `phase0/diamond/`, `phase0/diamond_phase2/` |
| HMMER Pfam domtbl + labels | **Multi-day** `hmmscan` | `phase0/.scratch/hmmer_phase2*/`, `phase0/labels_phase2/` |
| Key retrieval / seal TSVs+JSON | Exact result tables | `phase0/retrieval*/`, `phase0/reports/*summary*` |
| Gold tarballs | Snapshot of above | `phase0/archive/p0a_gold_*.tar.gz` |
| Pfam-A.hmm | Large download | `phase0/data/pfam/Pfam-A.hmm` |
| Panel genomes (FASTA/GFF) | Not tiny; panel-frozen | `phase0/genomes/` |

### 4.4 Safe to omit / delete (advisor guidance)

| Asset | Why drop |
|-------|----------|
| `phase0/logs/` (old `*.out`/`*.err`) | Regenerable; keep only last week if debugging |
| `phase0/.scratch/` **after** final labels written & archived | Temp HMMER / BLAST intermediates |
| `__pycache__/`, `.pytest_cache/`, `tmp_*` | Junk |
| Raw internet dumps duplicated elsewhere | Re-download (except Pfam if slow) |
| Superseded intermediate TSVs once sealed JSON/MD exist | Prefer `team_reviews/artifacts/` + sealed reports |
| Broken / empty resume scripts from failed submits | Noise |

### 4.5 Legacy gold bundle (optional) (LRC)

After HMMER resume finishes and labels are written (or even before, for features):

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
bash submit/p0a/backup_p0a_bundle.sh --with-shards
# Also tarball Phase2 + HMMER when ready, e.g.:
# tar -czf phase0/archive/phase2_hmmer_$(date +%Y%m%d).tar.gz \
#   phase0/cds_phase2 phase0/labels_phase2 phase0/identity_phase2 \
#   phase0/diamond_phase2 phase0/.scratch/hmmer_phase2_resume \
#   phase0/features phase0/archive/p0a_gold_*.tar.gz
```

Copy the archive to a path LeAnn owns or can read (see §6).

---

## 5. Reproducing results

### 5.1 Cheap / code-only

```bash
source phase0/p0a/env.sh
python -m unittest discover -s phase0/tests -q
```

Many sealed metrics are already in [`team_reviews/artifacts/`](team_reviews/artifacts/) — start there before re-running SLURM.

### 5.2 Phase0/1 retrieval (CPU, needs features on disk)

See [`phase0/README.md`](phase0/README.md) and:

```bash
sbatch submit/p0a/run_moe_eval_native.sh
sbatch submit/p0a/run_phase0_closeout.sh   # if closeout chain still relevant
```

### 5.3 Phase2 product seal path (expensive)

Checklist: [`team_reviews/2026-07-21_phase2_post_complementarity_lrc_checklist.md`](team_reviews/2026-07-21_phase2_post_complementarity_lrc_checklist.md)

```bash
# After HMMER labels exist:
SKIP_STAGES=hmmer bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

### 5.4 Workstream C BLAST ceiling (already closed)

Scripts: `phase0/p0a/71_blast_gap_ceiling.py`, `72_compare_blast_moe_on_gaps.py`  
Submit: `submit/p0a/run_blast_gap_ceiling.sh`  
Synced results: [`team_reviews/artifacts/blast_gap_ceiling.md`](team_reviews/artifacts/blast_gap_ceiling.md)

### 5.5 Open compute at handover time

| Job | Purpose | Note |
|-----|---------|------|
| LRC `24229657` | HMMER resume on `remaining.faa` (~252k seqs) | **Re-check on LRC** with `squeue`/`sacct` before emailing LeAnn; update this row. Salvage: `pfam.partial.domtblout`. Re-pack `05_hmmer_pfam_labels.tar.gz` after job finishes. |

**LeAnn username:** confirm LBL login **before** `setfacl` / rsync (talk credit: LeAnn Lindsey — do not guess).

When `24229657` completes:

1. Merge `pfam.partial.domtblout` + `pfam.remaining.domtblout`
2. `02_traditional_labels.py --reuse-domtblout …`
3. Merge into `cds_phase2` metadata (`70_merge_phase2_family_into_metadata.py`)
4. Resubmit A/E overnight bundle with `SKIP_STAGES=hmmer`

---

## 6. Transfer to LeAnn + permissions

Confirm her **exact LBL username** (talk credit: LeAnn Lindsey). Then either:

**A. ACL on your LRC tree (she reads in place):**

```bash
# example — replace USER
setfacl -R -m u:USER:rX /global/scratch/users/awang5/genomeocean-moe-j
setfacl -R -d -m u:USER:rX /global/scratch/users/awang5/genomeocean-moe-j
```

**B. Copy into her scratch (preferred for cleanup):**

```bash
# after she creates the dest dir
rsync -aH --info=progress2 \
  /global/scratch/users/awang5/genomeocean-moe-j/phase0/archive/ \
  /global/scratch/users/USER/genomeocean-moe-handover/
```

Also grant GitHub access to `jgi-genomeocean/genomeocean-moe-j` (branch `retrieval-based-pipeline-awang`) or push a handover tag.

**Email her:** repo URL + branch, this file path, archive path(s), product table in §1, and that HMMER job status.

---

## 7. LRC workspace cleanup checklist

Do this **after** archives exist and LeAnn confirms she can read them.

1. [ ] HMMER resume finished or explicitly abandoned; partial+remaining archived  
2. [ ] `backup_p0a_bundle.sh --with-shards` (+ Phase2 tarball) written under `phase0/archive/`  
3. [ ] Archive copied or ACL’d for LeAnn; she replied OK  
4. [ ] Push any unpushed commits on `retrieval-based-pipeline-awang`  
5. [ ] Delete regenerable junk: old logs, `__pycache__`, failed scratch, empty scripts  
6. [ ] Optionally remove large working trees from **your** scratch once her copy is verified  
7. [ ] Leave a short `HANDOVER_DONE.txt` in the archive with date + git SHA  

Suggested delete (only after archive verified):

```bash
# examples — review paths before rm
rm -rf phase0/logs/*
rm -rf phase0/tmp_* phase0/.pytest_cache
# after labels + archive:
# rm -rf phase0/.scratch/hmmer_phase2   # keep resume until merged/archived
```

---

## 8. Documentation map (reviewer trail)

| Topic | Start here |
|-------|------------|
| Artifact index | [`team_reviews/artifacts/README.md`](team_reviews/artifacts/README.md) |
| Gap niche Tier1+D2 seal | `team_reviews/2026-07-21_gap_niche_tier1_d2_*` |
| Concordant rescue (negative) | `team_reviews/2026-07-21_concordant_rescue_results_*` |
| Workstream B DIAMOND_BC3 | `team_reviews/2026-07-21_workstream_b_*` |
| Workstream C BLAST | `team_reviews/2026-07-23_blast_gap_ceiling_results_for_reviewer.md` |
| Workstream C critical review | `team_reviews/2026-07-23_blast_gap_ceiling_results_critical_review.md` |
| Overnight A/E tip | `team_reviews/2026-07-22_overnight_family_remote_E_tip.md` |
| Handover package audit | `team_reviews/2026-07-24_handover_package_audit.md` |

---

## 9. Contacts / hosts

| Role | Who / where |
|------|-------------|
| Advisor / GenomeOcean | Zhong Wang et al. (per talk acknowledgments) |
| Continuation scientist | LeAnn Lindsey — confirm username |
| Dori login | `awang5` interactive nodes under JGI |
| LRC account | `awang5` — Lawrencium `lr7` / `pc_jgiga` |

*Generated for internship closeout. Update git SHA and HMMER status when archives are finalized.*
