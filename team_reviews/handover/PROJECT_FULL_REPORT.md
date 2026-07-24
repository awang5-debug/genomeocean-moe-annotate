# GenomeOcean MoE retrieval annotator — full project report (handover)

**Audience:** LeAnn Lindsey (continuation) + advisors  
**Intern:** Anthony Wang (`awang5`)  
**Branch:** `retrieval-based-pipeline-awang`  
**Repo:** https://github.com/jgi-genomeocean/genomeocean-moe-j  
**Companion index:** [`../../HANDOVER.md`](../../HANDOVER.md)  
**Data status (Dori vs LRC):** [`DATA_STATUS.md`](DATA_STATUS.md)

This file is the **narrative + catalog**. `HANDOVER.md` is the **transfer checklist**. Large binaries are **not** on GitHub — they are packaged on LRC into clearly named tarballs (see §7).

---

## 1. Overarching goal

Build and critically test a **retrieval-based functional annotator** for prokaryotic CDS using representations from a GenomeOcean **Mixture-of-Experts (MoE)** model:

1. Extract CDS from a frozen genome panel.
2. Attach labels (broad composition-ish categories; Pfam family when available).
3. Build MoE routing / pooling feature views (`F1`…`F9`) and composition baselines (`BC1`…`BC4`, especially **`BC3_aa`**).
4. Retrieve nearest atlas neighbors and transfer labels (hit@k, precision, coverage, abstain).
5. Ask whether MoE features beat — or usefully complement — strong composition controls and classical search (**DIAMOND**).

**Locked product conclusion (do not reopen casually):**

| Decision | Outcome |
|----------|---------|
| Default product | **`DIAMOND_BC3`** = selective DIAMOND + BC3 fill on DIAMOND gaps |
| MoE as default gap filler | **No** |
| MoE product Pass / `DIAMOND_MoE_BC3` | **Not authorized** |
| BLAST on DIAMOND gaps (Workstream C) | Closed as **`mixed_recovery`** (some gap salvage; not a MoE substitute) |

Pointers: [`../../seal.md`](../../seal.md), Workstream B/C notes under `team_reviews/2026-07-21_*` and `2026-07-23_*`.

---

## 1b. Locked results at a glance (from `team_reviews/artifacts/`)

| Claim | Key numbers | Artifact |
|-------|-------------|----------|
| **B · DIAMOND_BC3 Pass** | n_gap=21424 / 74 genomes; DIAMOND_only prec 0.984 / cov 0.850; DIAMOND_BC3 prec 0.912 / cov 1.000; BC3-fill stratum prec 0.506 (n_fill=19023) | `phase2_diamond_bc3_confirm.*` |
| **Concordant rescue (negative)** | R_concordant n=208; Comp-only harm:help ≈19.6; niche_hypotheses_passed=False; no MoE Pass | `moe_concordant_rescue_dossier.*` |
| **C · BLAST ceiling** | cohort `no_raw_alignment` n=3471; decision `mixed_recovery`; BLAST hit_rate 0.299 / cov 0.015 (52 correct); MoE n_correct 993; BC3 1323 | `blast_gap_ceiling.*` |
| Product non-claims | MoE default gap filler **No**; `DIAMOND_MoE_BC3` **not authorized** | seal + B/C artifacts |

Plots used in talks: `phase0/reports/figures/fig1_*.png` … `fig9_*.png`, `figures/talk/talk_fig_*.png`.

---

## 2. How the project progressed (story arc)

### Phase 0 — Can MoE retrieval annotate?

- Built 20-genome P0-A panel: extract CDS → identity clusters → splits → atlas.
- GPU-extracted MoE routing features; merged to `F1`…`F7` (+ later `F9` windows).
- Ran native retrieval, hard-identity stress, hybrids, annotator prototypes.
- **Finding:** under honest splits / identity masking, **MoE views generally lost to composition (`BC3_aa`)** on broad-label retrieval. MoE alone was not a drop-in annotator win.

Key artifacts: `phase0/reports/moe_native_summary.md`, `moe_hard_identity_summary.md`, `f9_experiment_report.md`, figures `fig1`–`fig3`, talk figures under `phase0/reports/figures/talk/`.

### Phase 1 — Stress composition; geometry / residual probes

- **Composition-weak regimes** (remote family, fragments, hypo-evidenced): ask where composition should struggle.
- **Pooling ablations** (`F7_max`, tertile, slide, …).
- **Phase 1C geometry residual:** PCA / residual probes vs BC3; DIAMOND family ceiling reference.
- **Finding:** composition remains strong; residual MoE signal was not sufficient to overturn the product framing. Secondary metrics (precision@k, MRR) documented but did not reopen the hit@10 gate.

Key scripts: `run_composition_weak_*.sh`, `run_pooling_ablation.sh`, `run_geometry_residual_phase1c.sh`.

### Phase 2 — Product path: DIAMOND gaps + “is MoE still useful?”

Shifted question from “MoE vs BC3 overall” to:

> When **DIAMOND fails / abstains**, can MoE (or BC3) recover function? Does MoE occupy a **gap niche**?

Workstreams (locked language):

| ID | Question | Outcome |
|----|----------|---------|
| **A** | MoE enrichment on DIAMOND gaps; metric/label sensitivity | Partial → family/HMMER path; niche quantification in artifacts |
| **B** | Seal **`DIAMOND_BC3`** on confirmation gaps | **Pass** (product) |
| **C** | BLAST / DIAMOND-ultra ceiling on gaps vs MoE/BC3 | **`mixed_recovery`**; closed |
| Concordant rescue | MoE+BC3 concordant niche | **Powered negative** (no MoE Pass) |
| **E** | Decision package / non-claims | Assembled when A/B/C inputs exist |

HMMER Phase2 family labels: multi-day LRC job; **resume job `24229657`** may still be running at handoff — package whatever domtbl exists; refresh after completion.

---

## 3. Directory map (names matter)

### 3.1 Code hosts

| Host | Path | Role |
|------|------|------|
| **Dori** | `/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j` | Git checkout: code, docs, talks, **small** synced artifacts |
| **LRC** | `/global/scratch/users/awang5/genomeocean-moe-j` | **Canonical data**: features, Phase2, DIAMOND, HMMER, full metrics |

### 3.2 Important `phase0/` folders (on LRC; many gitignored)

| Folder | What it is | Pack tarball |
|--------|------------|--------------|
| `phase0/cds/` | Phase1 CDS metadata + DNA/protein FASTA + vectors | `01_…` |
| `phase0/cds_phase2/` | Phase2 expanded panel CDS | `01_…` |
| `phase0/labels/`, `labels_phase2/` | Broad / family / architecture labels | `01_…`, `05_…` |
| `phase0/splits/`, `splits_phase2/` | Train/atlas/query split TSVs | `01_…` |
| `phase0/identity/`, `identity_phase2/` | MMseqs cluster assignments | `01_…` |
| `phase0/features/` | **`F1.npy`…`F9.npy`**, BC\* baselines, manifest | `02_…` |
| `phase0/features_phase2/` | Phase2 MoE matrices (if present) | `02_…` |
| `phase0/retrieval/` | Metrics + (large) top-k / per-query tables | `03_…` (+ optional top-k) |
| `phase0/retrieval_phase2/` | Phase2 gap retrieval outputs | `04_…` |
| `phase0/diamond/`, `diamond_phase2/` | DIAMOND DBs / predictions / gaps | `04_…` |
| `phase0/reports/` | Summaries, decision JSON/MD, **figures** | `00_…`, `03_…` |
| `phase0/genomes/` | Panel FASTA/GFF | optional `INCLUDE_GENOMES=1` |
| `phase0/data/pfam/` | `Pfam-A.hmm` (large) | optional with genomes |
| `phase0/.scratch/hmmer_phase2*` | HMMER domtbl salvage / resume | `05_…` |
| `phase0/archive/leann_handover_<stamp>/` | **Handoff package root** | (created by pack script) |
| `team_reviews/` | Reviewer tips, seals, presentations | `00_…` |
| `team_reviews/artifacts/` | Compact sealed JSON/MD results | `00_…`, `03_…` |
| `submit/p0a/` | SLURM entrypoints | GitHub |
| `phase0/p0a/` | Python pipeline steps | GitHub |

### 3.3 Key data files (labels / metrics)

| File (relative to repo) | Meaning |
|-------------------------|---------|
| `phase0/cds/cds_metadata.tsv` | One row per CDS: ids, organism, splits, labels, lengths, … |
| `phase0/cds/protein_sequences.faa` | Protein FASTA (test sequences) |
| `phase0/cds/cds_sequences.fna` | Nucleotide CDS FASTA |
| `phase0/cds/cds_vectors.npz` | Composition vectors used for BC\* |
| `phase0/features/F7.npy` | Primary MoE pooled view used in many evals |
| `phase0/features/F1.npy`…`F5.npy`, `F9*.npy` | Other MoE views / windows |
| `phase0/features/BC3_aa_comp_*.npz` | Amino-acid composition baseline splits |
| `phase0/features/feature_manifest.json` | Feature inventory + provenance |
| `phase0/retrieval/moe_native_metrics.tsv` | MoE-only hit@k-style matrix |
| `phase0/retrieval/moe_hard_identity_metrics.tsv` | MoE vs BC at hard identity |
| `phase0/retrieval/*metrics*.tsv` | Other sweep / hybrid / F9 metrics |
| `phase0/reports/*summary*.md` | Human-readable result writeups |
| `team_reviews/artifacts/phase2_diamond_bc3_confirm.*` | Workstream B seal numbers |
| `team_reviews/artifacts/gap_niche_*.` | Gap niche enrichment / Tier1+D2 |
| `team_reviews/artifacts/moe_concordant_rescue_dossier.*` | Concordant rescue negative |
| `team_reviews/artifacts/blast_gap_ceiling.*` | Workstream C |
| `team_reviews/artifacts/gap_metric_sensitivity.*` | Workstream A sensitivity |
| `seal.md` | Short B seal digest |

---

## 4. SLURM scripts catalog (`submit/p0a/`)

Grouped by purpose. Full one-liners are in each script’s header comment.

### 4.1 Panel / labels / features (build)

| Script | Purpose |
|--------|---------|
| `run_pipeline.sh` | CPU: manifest → extract → vectors → identity → splits |
| `run_identity.sh` | MMseqs identity only |
| `run_moe_smoke.sh` | Small MoE F1 smoke |
| `run_moe_extract_genome.sh` | GPU array: per-genome routing extract |
| `run_moe_merge_f1.sh` / `run_moe_merge_features.sh` | Merge shards → `F*.npy` |
| `run_traditional_labels.sh` | Phase1 HMMER Pfam labels |
| `run_multidomain_labels.sh` / `run_multidomain_eval.sh` | Multi-domain labels + eval |
| `run_phase2_extract.sh` | Phase2 CDS extract |
| `run_phase2_cds_vectors.sh` | Phase2 composition vectors |
| `run_phase2_labels_identity.sh` | Phase2 broad labels + identity |
| `run_phase2_moe_extract.sh` / `run_phase2_moe_merge.sh` | Phase2 MoE features |
| `run_phase2_traditional_labels.sh` | Phase2 HMMER + metadata merge |
| `run_phase2_hmmer_resume.sh` | Resume timed-out Phase2 HMMER |

### 4.2 Retrieval / annotator eval

| Script | Purpose |
|--------|---------|
| `run_eval.sh` / `run_eval_sweep.sh` | Atlas + retrieval sweeps |
| `run_head_to_head.sh` | Controlled MoE vs BC3 head-to-head |
| `run_moe_eval_native.sh` | F1–F7 native matrix |
| `run_moe_eval_hard_identity.sh` | Hard-identity MoE vs BC |
| `run_moe_eval_f9_*.sh` / `run_moe_eval_hybrid_sweeps.sh` | F9 + hybrids |
| `run_moe_eval_rigorous_f1f7.sh` / `run_moe_post_rigorous.sh` | Rigorous reporting |
| `run_annotate*.sh` | kNN annotators (hybrid / MoE / v2) |
| `run_family_retrieval.sh` | Family-level retrieval |
| `run_pooling_ablation.sh` | Pooling variants vs BC3 |
| `run_overnight*.sh` / `run_moe_overnight*.sh` | Chained overnight submits |
| `run_phase0_closeout.sh` | Phase0 closeout chain |

### 4.3 Composition-weak / geometry (Phase 1B/1C)

| Script | Purpose |
|--------|---------|
| `run_composition_weak_ac.sh` | Regimes A+C |
| `run_composition_weak_b_prep.sh` | Regime B fragment prep |
| `run_composition_weak_hygiene.sh` / `run_composition_weak_rebuild_a.sh` | Hygiene / confirmatory A |
| `run_geometry_residual_phase1c.sh` | G1/G2/G3 geometry residual |
| `run_secondary_metrics_closeout.sh` | Secondary metrics without reopening gate |

### 4.4 Phase2 product / gaps (A/B/C/E)

| Script | Purpose |
|--------|---------|
| `run_phase2_diamond_dev.sh` / `run_phase2_diamond_confirm.sh` | DIAMOND on Phase2 |
| `run_phase2_moe_gap_retrieval.sh` | MoE vs BC3 on formal gaps |
| `run_phase2_f7_pca20.sh` | PCA-reduced F7 for Phase2 |
| `run_phase2_coverage_annotator.sh` | Coverage-aware annotator stages |
| `run_gap_niche_enrichment.sh` / `run_gap_niche_tier1_d2.sh` | Gap niche stats |
| `run_gap_family_retrieval_confirm.sh` | Family retrieval on gap IDs |
| `run_gap_metric_sensitivity.sh` | Metric/label sensitivity (A) |
| `run_diamond_bc3_confirm_seal.sh` | **Seal DIAMOND_BC3 (B)** |
| `run_join_remote_identity.sh` | Remote identity join for packaging |
| `run_moe_concordant_rescue_dossier.sh` | Concordant rescue dossier |
| `run_blast_gap_ceiling.sh` | **Workstream C** BLAST ceiling |
| `run_phase2_decision_package.sh` | Workstream E package |
| `run_phase2_post_complementarity_bundle.sh` | Dependent A/E overnight chain |

### 4.5 Backup / handover

| Script | Purpose |
|--------|---------|
| `backup_p0a_bundle.sh` | Legacy gold tarball (F1–F9 + core eval) |
| `backup_lrc_full_now.sh` | Wrapper: gold + index |
| **`package_leann_handover.sh`** | **Preferred LeAnn pack** → Drive-ready named tarballs |

---

## 5. Python steps (`phase0/p0a/`) — by number band

| Band | Role | Examples |
|------|------|----------|
| `00`–`06` | Manifest, extract, labels, identity, splits, atlas | `01_extract_cds.py`, `05_splits.py` |
| `07_*` | MoE merge / F2–F10 / verify / manifest | `07_merge_routing_shards.py`, `07_compute_f7.py` |
| `08`–`17` | Retrieval, metrics, annotator, reports | `08_retrieval.py`, `12_annotate_queries.py` |
| `18`–`27` | MoE summaries, F9/F1–F7 rigor, pooling/MD | `18_moe_native_summary.py` |
| `28`–`43` | Phase1B/1C composition-weak + geometry | `34_composition_weak_decision.py`, `38_geometry_retrieval_summary.py` |
| `44`–`55` | Phase2 panel / coverage annotator scaffolding | `44_build_phase2_panel.py` |
| `56`–`72` | Gap niche, DIAMOND stitch/seal, concordant, BLAST, E | `66_seal_diamond_bc3_confirm.py`, `71_blast_gap_ceiling.py`, `72_compare_blast_moe_on_gaps.py` |

---

## 6. Results already synced to git (small)

Under [`../artifacts/`](../artifacts/):

| Artifact stem | Story |
|---------------|-------|
| `phase2_diamond_bc3_confirm` | B seal — product Pass |
| `gap_niche_enrichment` / `gap_niche_tier1_d2` | A niche quantification |
| `gap_metric_sensitivity` | A multi-metric family sensitivity |
| `moe_concordant_rescue_dossier` | Concordant rescue negative |
| `blast_gap_ceiling` | C mixed_recovery |

Plots (git): `phase0/reports/figures/fig1_*.png` … `fig9_*.png` and `figures/talk/talk_fig_*.png`.

Talks/posters: see `HANDOVER.md` §2.

---

## 7. LRC package layout (what you upload / copy to laptop)

Created by:

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
bash submit/p0a/package_leann_handover.sh
# recommended full pack for laptop/Drive (512 GB free is enough):
INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
```

**Output directory (clear name):**

`phase0/archive/leann_handover_<YYYYMMDD_HHMMSS>/`

| File name | Contents (restore paths preserved under `phase0/…`) |
|-----------|-----------------------------------------------------|
| `00_docs_talks_figures.tar.gz` | `HANDOVER.md`, this report, `team_reviews/` talks+tips, `phase0/reports/figures/`, sealed `artifacts/` |
| `01_cds_sequences_labels_splits.tar.gz` | `cds/`, `cds_phase2/`, labels, splits, identity, manifests |
| `02_moe_and_baseline_features.tar.gz` | `F*.npy`, `BC*`, manifests, optional shards |
| `03_retrieval_metrics_and_reports.tar.gz` | metrics TSVs + reports (large top-k excluded unless `INCLUDE_TOPK=1`) |
| `04_phase2_diamond_gap_product.tar.gz` | `diamond*`, `retrieval_phase2`, calibration, atlas |
| `05_hmmer_pfam_labels.tar.gz` | HMMER domtbl + `labels_phase2` |
| `README_START_HERE.md` | Human index written at pack time |
| `INVENTORY.txt` | Every `OK` / `MISS` path |
| `CHECKSUMS.sha256` | Checksums |
| `github_safe/` | ≤5 MiB mirror for optional git commit |

Each tarball also contains a `LABEL.txt` describing itself.

**Size feasibility:** expect on the order of **tens of GB** (shards + top-k + Pfam can push higher, still ≪ 512 GB). Fine for laptop download → Google Drive. **Not** fine for GitHub LFS-less push of features/FASTA.

**Dry inventory only (no tar):**

```bash
DRY_RUN=1 bash submit/p0a/package_leann_handover.sh
```

---

## 8. Recommended handoff sequence (after reading this)

1. Push git commits that contain this report + packer (from Dori when credentials work).
2. On LRC: `git pull` then **full** `package_leann_handover.sh` with `INCLUDE_*=1`.
3. Read `INVENTORY.txt` / `MISSING_CRITICAL` — fix gaps or note HMMER still running.
4. Download `leann_handover_<stamp>/` to laptop (or `rsync` to Drive sync folder).
5. Upload to shared Google Drive; send LeAnn link + git branch + this report path.
6. Optionally commit `github_safe/` only.
7. Clean LRC only after LeAnn confirms she can open the archives.

---

## 9. What not to claim

- MoE did **not** win a default product Pass over DIAMOND→BC3.
- Concordant MoE+BC3 rescue did **not** justify `DIAMOND_MoE_BC3`.
- BLAST gap ceiling is **not** “use BLAST instead of MoE for product”; it is a **ceiling / mixed_recovery** calibration of the gap cohort.

---

*Generated for internship closeout. Update git SHA and HMMER job status when the LRC package is finalized.*
