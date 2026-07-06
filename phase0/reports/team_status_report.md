# MoE Retrieval Annotator — Team Status Report

**Date:** 2026-07-06 (afternoon, Pacific)  
**Branch:** `retrieval-based-pipeline-awang`  
**Commits:** `c82efa9` (F3–F7 pipeline) · `3fe6e72` (NPZ save fix)  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`

---

## Executive summary (30 seconds)

We are building a **MoE-derived retrieval annotator**: extract **routing features** from the GenomeOcean MoE model, retrieve similar atlas CDS, and assign **broad functional labels**. Phase 0 infrastructure is in place on **20 model-organism genomes** (18 bacteria + 2 archaea). **F1–F7** features were merged and verified today. **MoE-native evaluation is running now** (job `23747203`); tonight we expect to know whether extended views (especially **F7**) beat earlier **F2** results and how MoE compares to **BC3_aa** at **hard** identity.

---

## 1. Project goal

| What we build | What we do *not* ship as the prototype |
|---------------|----------------------------------------|
| kNN annotator using **MoE routing views** (F1–F7) | AA-composition baseline **BC3_aa** as the default feature |
| Retrieval@10 + majority-vote **broad** labels | Taxonomic (genus) classification as the product |
| Honest comparison vs composition controls | Claiming MoE wins without evidence |

**BC3_aa** = 20-dim amino-acid composition vector (traditional sequence statistic). It is a **control**, not the MoE story.

---

## 2. Data corpus (verified)

| Metric | Value | Source |
|--------|------:|--------|
| Genomes | 20 | `phase0/data/genomes_manifest.tsv` |
| Annotated CDS (manifest) | **70,201** | sum of `n_cds_annotated` |
| CDS metadata rows | **70,120** | `phase0/cds/cds_metadata.tsv` (70,121 lines incl. header) |
| Finite MoE feature rows | **70,081 (99.9%)** | `feature_verify_report.md`, merge job `23747202` (LRC) |
| CDS per genome | **1,529 – 8,199** (mean **~3,510**) | manifest |

![CDS per genome](figures/fig5_cds_per_genome.png)

**Atlas / query sizes (random split, from eval logs):** ~**44,580** atlas CDS · ~**13,725** query CDS.

---

## 3. MoE feature views (completed Jul 6)

Each view is a **per-CDS** vector aggregated over tokens in that gene's sequence (not global expert statistics).

| View | Dim | Definition |
|------|----:|------------|
| **F1** | 96 | Mean MoE router softmax per layer (12×8 experts) |
| **F2** | 96 | CLR transform of F1 (compositional reparameterization) |
| **F3** | 96 | Per-layer histogram: fraction of tokens where each expert is **top-1** |
| **F4** | 336 | Per-layer histogram of **top-2 expert pairs** |
| **F5** | 716 | Layer-to-layer top-1 expert transitions + routing entropy |
| **F7** | 812 | Standardized concat(**F2**, **F5**) — planned **PRIMARY_VIEW** |

**Not implemented yet:** **F6/F8** (hidden-state views; leakage risk), **F9** (300/600/900 bp windows inside CDS), **F10** (likelihood/OOD).

**Merge job `23747202`:** COMPLETED in **27 min** · verification **PASSED** · all `F1.npy`–`F7.npy` written Jul 6.

---

## 4. Prior results — head-to-head (Jul 3, job `23586124`)

Matched comparison using **F2-era** views only (before F3–F7).  
**Setting:** medium identity · **broad** label · retrieval@10 · **n = 6,392** queries (random split).

![Head-to-head prior](figures/fig1_head_to_head_prior.png)

| View | random \| broad @10 | Notes |
|------|--------------------:|-------|
| **BC3_aa** (control) | **0.8766** | Best single view |
| F2 + BC3_aa hybrid | 0.8586 | Improves F2 alone (+0.09) but dilutes BC3_aa |
| **F2** (MoE) | 0.7691 | Weakest of the three |

**leave_genus | broad | medium** (cross-genus functional retrieval, **n = 5,063** queries; job `23586124`, `validation_report.md`):

| View | broad@10 | Notes |
|------|---------:|-------|
| **BC3_aa** (control) | **0.8538** | Best single view |
| F2 + BC3_aa hybrid | 0.8418 | Improves F2 (+0.09) but still below BC3_aa |
| **F2** (MoE) | 0.7484 | ~0.11 below BC3_aa |

Same ranking on both splits: **BC3_aa > hybrid > F2**. Tonight's F3–F7 eval tests whether extended routing views close that gap.

---

## 5. Weekend incident & recovery (Jul 4–6)

| Step | Outcome |
|------|---------|
| GPU re-extract (20 genomes) | Computation **succeeded**; save **failed** (NumPy wrote `*.npz.tmp.npz`) |
| Manual recovery | Promoted 20 shard files; metadata row counts **all matched** |
| Merge + verify (`23747202`) | **PASSED** |
| Code fix (`3fe6e72`) | `atomic_io.py` + regression test; pushed to GitHub |

---

## 6. Current LRC jobs (Jul 6 afternoon snapshot)

| Job | Step | SLURM limit | Est. wall time | Status |
|-----|------|------------:|---------------:|--------|
| `23747202` | Merge F1–F7 + verify | 1 hr | **0.45 hr** | **DONE** |
| **`23747203`** | MoE-native eval (F1–F7) | **10 hr** | **3–8 hr** | **RUNNING** (~45 min when last checked) |
| `23747204` | Hard-id: F7/F2 vs BC3_aa | 4 hr | 1–2 hr | Pending |
| `23747205` | MoE annotator (F7) + top-k export | 2 hr | 0.5–1 hr | Pending |

![Pipeline timeline](figures/fig3_pipeline_status.png)

### What job `23747203` actually runs

Four **eval blocks** (each = split + label combination):

| Block | Split | Label scored | Identity levels | Purpose |
|-------|-------|--------------|-----------------|---------|
| 1 | `random` | **broad** | medium, hard, very_hard | Main functional metric (easy neighbors) |
| 2 | `random` | genus | medium, hard, very_hard | **QA / leakage diagnostic only** |
| 3 | `leave_genus` | **broad** | medium, hard, very_hard | Cross-genus functional retrieval |
| 4 | `leave_genus` | genus | medium only | Expected ~0 — split sanity check |

Within each block, **all 7 views** (F1–F7) are scored at the listed identity levels → **70 view×identity passes** (7 views × 10 identity-settings across blocks 1–4).

![Eval workload](figures/fig4_eval_workload.png)

### In-progress snapshot (diagnostic only — do not present as main result)

Job `23747203` at ~45 min, **random \| genus \| medium**, n=13,725:

![Partial genus eval](figures/fig2_moe_views_genus_partial.png)

F4/F5 slightly ahead of F1–F3 on this **taxonomy** diagnostic. **Primary results** will be **broad** labels in `moe_native_summary.md`.

---

## 7. How evaluation works (for team questions)

### Three independent knobs

1. **Split** — who can appear as atlas neighbors  
   - `random`: mixed train/test  
   - `leave_genus`: query genus **absent** from atlas (harder generalization)

2. **Label** — what makes a neighbor "correct"  
   - **`broad`**: same coarse functional category (**annotation target**)  
   - `genus`: same taxonomy (**QA only** — checks if features encode taxonomy vs function)

3. **Identity** — which atlas CDS are **removed before** kNN (MMseqs2 aa clusters)  
   - `medium`: drop same **cluster_90** (≥90% aa identity)  
   - `hard`: drop **cluster_70**  
   - `very_hard`: drop **cluster_50**  

Identity is **not** defined from retrieval results; it is a pre-filter on the atlas.

### retrieval@10

For each query: retrieve top-10 atlas neighbors (after exclusions). **Hit = 1** if **any** of the 10 shares the query label (binary per query). Reported score = fraction of queries with a hit.

### Annotator (job `23747205`)

Uses **F7** (fallback F2): majority vote of neighbors' **broad** labels → `phase0/annotations/query_broad_moe_F7.tsv`.

---

## 8. Outputs expected tonight

| File | Content |
|------|---------|
| `phase0/reports/moe_native_summary.md` | Best MoE view; broad@10 across identity ladder |
| `phase0/reports/moe_hard_identity_summary.md` | F7/F2 vs BC3_aa @ hard/very_hard |
| `phase0/annotations/query_broad_moe_F7.tsv` | Prototype predictions |
| `phase0/retrieval/retrieval_topk_moe_F7.tsv` | Example neighbors for review |

---

## 9. Decision framing (honest)

| If tonight shows… | Interpretation |
|-------------------|----------------|
| F7 (or F4/F5) beats F2 on **broad**, especially `leave_genus` | Extended routing views add signal → ship F7 annotator |
| MoE best view beats BC3_aa at **hard/very_hard** | MoE helps when homology is weak → strong prototype story |
| MoE still loses to BC3_aa everywhere | Valid **negative result** for whole-CDS routing; next step = **F9 windows** (in plan), not abandoning MoE program |
| Genus@10 high but broad@10 low | Features encode taxonomy — leakage risk for functional claims |

---

## 10. Known limitations (say upfront)

- **20 genomes** (limited taxonomic breadth; 18 bacteria + 2 archaea) — not enough for strong remote-homology claims alone  
- **Whole-CDS aggregation** — may blur multi-domain genes; F9 not built  
- **Broad labels** — coarse; precision/recall tradeoffs not fully calibrated yet  
- **Prior head-to-head** used F2 only — tonight is the first full **F1–F7** comparison  

---

## 11. Regenerate report / figures

**For team sharing (recommended):** build HTML + PowerPoint with embedded figures:

```bash
cd /path/to/genomeocean-moe-j
source phase0/p0a/env.sh
python phase0/reports/build_team_report.py
```

| Output | Use |
|--------|-----|
| `phase0/reports/team_status_report.html` | Email or browser — **all figures embedded**; File → Print → PDF |
| `phase0/reports/team_status_report.pptx` | Present in PowerPoint / Google Slides |
| `phase0/reports/figures/*.png` | Individual charts |

After tonight's eval, edit data in `generate_team_status_report.py`, then re-run `build_team_report.py`.

---

## 12. Push to GitHub (optional)

Trackable report artifacts (see `.gitignore` exceptions):

```bash
git add .gitignore \
  phase0/reports/team_status_report.md \
  phase0/reports/generate_team_status_report.py \
  phase0/reports/build_team_report.py \
  phase0/reports/team_status_report.css \
  phase0/reports/team_status_report.html \
  phase0/reports/team_status_report.pptx \
  phase0/reports/figures/
git commit -m "Add team status report (HTML/PPTX) and figures for Phase 0 MoE eval."
git push origin retrieval-based-pipeline-awang
```

---

*Snapshot before completion of jobs 23747203–23747205. Update §4–§6 with final metrics from LRC when available.*
