# MoE Retrieval Annotator — Team Status Report

**Date:** 2026-07-09 (Phase 0 closeout complete)  
**Branch:** `retrieval-based-pipeline-awang`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`

---

## Executive summary (30 seconds)

We built a **MoE-derived retrieval annotator** end-to-end on **20 model-organism genomes** (18 bacteria + 2 archaea): GPU extraction of routing features **F1–F9**, merge/verify, retrieval evaluation, and an **F7 prototype annotator**.

**Main finding (whole-CDS routing):** **F7** is the best MoE view but beats **F2** by only **+0.0005** on easy `random|medium` broad@10. **BC3_aa** (amino-acid composition) wins by **~9–11 percentage points** on **`leave_genus` + hard/very_hard** — paired bootstrap CIs entirely below zero.

**F9 window experiment (Jul 8–9):** **Negative.** F9@10 = **0.745** vs F7 **0.761** vs BC3_aa **0.853** on `leave_genus|broad|hard` (n≈5,063). Window sizes 300/600/900 bp do not beat whole-CDS F7.

**Phase 0 closeout (Jul 9):** Hybrid F7+BC3_aa vs BC3_aa: aggregate **+0.26 pp** on `leave_genus|hard`, but **paired CI [−0.61, +1.09] pp, p = 0.56** — **inconclusive**. Do **not** ship hybrid as validated. Stratified F7 vs BC3_aa: **3/26** strata favor F7 (exploratory only).

**Verdict:** Valid **negative result** for pooled MoE routing vs composition on this 20-genome panel. **Do not** claim MoE beats BC3_aa. **Phase 1** (see `phase0/reports/phase1_preregistration.md`): pooling ablations, family/Pfam labels, MoE annotator v2 with abstain — scale genomes only after pre-registered MoE signal.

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
| CDS metadata rows | **70,120** | `phase0/cds/cds_metadata.tsv` |
| Finite MoE feature rows | **70,081 (99.9%)** | merge job `23747202` |
| CDS per genome | **1,529 – 8,199** (mean **~3,510**) | manifest |

![CDS per genome](figures/fig5_cds_per_genome.png)

**Atlas / query sizes (random split):** ~**44,580** atlas CDS · ~**13,725** query CDS · **6,392** scored queries per broad@10 metric.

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
| **F7** | 812 | Standardized concat(**F2**, **F5**) — **PRIMARY_VIEW** |
| **F9** | 96×3 | Window-level routing (300/600/900 bp) + concat — **tested Jul 8–9, negative** |

**Not implemented:** **F6/F8** (hidden-state views), **F10** (likelihood/OOD).

---

## 4. Final results — MoE view ranking (job `23747203`)

**Setting:** random split · **broad** label · medium identity · retrieval@10 · **n = 6,392**

![MoE view ranking](figures/fig2_moe_views_broad_final.png)

| Rank | View | broad@10 | Δ vs F2 |
|-----:|------|----------:|--------:|
| 1 | **F7** | **0.7696** | +0.0005 |
| 2 | F2 | 0.7691 | — |
| 3 | F5 | 0.7636 | −0.0055 |
| 4 | F4 | 0.7620 | −0.0071 |
| 5 | F3 | 0.7588 | −0.0103 |
| 6 | F1 | 0.7538 | −0.0153 |

**F7 identity ladder** (random | broad): medium **0.7696** → hard **0.7672** → very_hard **0.7653** (small drop as paralog masking tightens).

**Interpretation:** Extended routing views (F3–F5) and their concat (**F7**) do **not** materially beat **F2**. F2 score is unchanged from the Jul 3 head-to-head (0.7691).

---

## 5. Final results — MoE vs composition (job `23747204`)

**Setting:** broad@10 · **n = 6,392** · compares **F7** (best MoE) and **F2** vs **BC3_aa**

![MoE vs BC3_aa](figures/fig3_moe_vs_bc3_final.png)

### random split

| Identity | F7 (MoE) | F2 (MoE) | BC3_aa | Gap (BC3 − F7) |
|----------|----------:|---------:|-------:|---------------:|
| medium | 0.7696 | 0.7691 | 0.8766* | 0.1070 |
| hard | 0.7672 | 0.7681 | 0.8728 | 0.1056 |
| very_hard | 0.7653 | 0.7677 | 0.8634 | 0.0981 |

\*BC3_aa medium from Jul 3 head-to-head (`23586124`); hard/very_hard from job `23747204`.

### leave_genus split (cross-genus functional retrieval)

| Identity | F7 (MoE) | F2 (MoE) | BC3_aa | Gap (BC3 − F7) |
|----------|----------:|---------:|-------:|---------------:|
| hard | 0.7612 | 0.7482 | 0.8532 | 0.0920 |
| very_hard | 0.7586 | 0.7472 | 0.8428 | 0.0842 |

**Interpretation:** BC3_aa wins at every setting. F7 improves over F2 on leave_genus (+1.3 pp at hard) but remains ~9 pp below BC3_aa. Stricter identity masking does **not** help MoE catch up.

---

## 6. Prior baseline — Jul 3 head-to-head (job `23586124`)

F2-era comparison before F3–F7 existed. Same random | broad | medium setting.

![Head-to-head prior](figures/fig1_head_to_head_prior.png)

| View | random \| broad @10 | leave_genus \| broad @10 |
|------|--------------------:|-------------------------:|
| **BC3_aa** | **0.8766** | **0.8538** |
| F2 + BC3_aa hybrid | 0.8586 | 0.8418 |
| **F2** (MoE) | 0.7691 | 0.7484 |

Jul 6 F7 (0.7696 random, 0.7612 leave_genus/hard) is a marginal MoE improvement over F2 only.

---

## 7. Pipeline completion (Jul 6)

| Job | Step | Wall time | Status |
|-----|------|----------:|--------|
| `23747202` | Merge F1–F7 + verify | **27 min** | COMPLETED |
| `23747203` | MoE-native eval (F1–F7) | **1 hr 25 min** | COMPLETED |
| `23747204` | Hard-id: F7/F2 vs BC3_aa | **9 min** | COMPLETED |
| `23747205` | MoE annotator (F7) + top-k | **~1 min** | COMPLETED |

![Pipeline timeline](figures/fig4_pipeline_complete.png)

### Deliverables on LRC

| File | Status |
|------|--------|
| `phase0/features/F1.npy` – `F7.npy` | Written, verified |
| `phase0/reports/moe_native_summary.md` | Written |
| `phase0/reports/moe_hard_identity_summary.md` | Written |
| `phase0/annotations/query_broad_moe_F7.tsv` | **9.3 MB** — prototype predictions |

---

## 8. How evaluation works (for team questions)

### Three independent knobs

1. **Split** — who can appear as atlas neighbors  
   - `random`: mixed train/test  
   - `leave_genus`: query genus **absent** from atlas (harder generalization)

2. **Label** — what makes a neighbor "correct"  
   - **`broad`**: same coarse functional category (**annotation target**)  
   - `genus`: same taxonomy (**QA only**)

3. **Identity** — atlas CDS removed **before** kNN (MMseqs2 aa clusters)  
   - `medium`: drop same **cluster_90** (≥90% aa identity)  
   - `hard`: drop **cluster_70**  
   - `very_hard`: drop **cluster_50**

### retrieval@10

For each query: retrieve top-10 atlas neighbors (after exclusions). **Hit = 1** if **any** of the 10 shares the query label. Score = fraction of queries with a hit.

---

## 9. Conclusions and next steps

| Finding | Implication |
|---------|-------------|
| F7 best MoE view (+0.0005 vs F2) | Ship F7 as prototype MoE view; gain from F3–F5 is negligible at whole-CDS scale |
| BC3_aa leads by ~9–11 pp everywhere | Honest negative result for whole-CDS routing vs composition on this 20-genome panel |
| F7 +1.3 pp over F2 on leave_genus/hard | Small cross-genus signal in extended views; not enough to beat BC3_aa |
| Hybrid F7+BC3_aa inconclusive | Aggregate +0.26 pp but paired CI crosses zero — defer hybrid annotator |
| Pipeline end-to-end works | Recovery from Jul 4 save bug succeeded; annotator delivered |

**Phase 1 next (pre-registered):**

1. **Pooling ablations** — max / mean+max / tertile / sliding-window (one GPU re-extract)
2. **GFF Pfam family labels** → `--label-field family` retrieval eval
3. **MoE annotator v2** — broad + family output, calibration, abstain (F10 confidence)
4. **HMMER Pfam confirmatory holdout** — independent family ground truth
5. **Scale genomes** — only after MoE beats BC3_aa on leave_genus|hard with paired CI support

---

## 10. Known limitations (say upfront)

- **20 genomes** — limited taxonomic breadth; 18 bacteria + 2 archaea  
- **Whole-CDS aggregation** — may blur multi-domain genes; F9 not built  
- **Broad labels** — coarse functional categories  
- **Composition baseline is strong** on this benchmark — not a failure of engineering, but of the hypothesis at this feature scale  

---

## 11. Regenerate report / figures

```bash
cd /path/to/genomeocean-moe-j
source phase0/p0a/env.sh
python phase0/reports/build_team_report.py
```

| Output | Use |
|--------|-----|
| `phase0/reports/team_status_report.html` | Browser / email — figures embedded; Print → PDF |
| `phase0/reports/team_status_report.pptx` | PowerPoint / Google Slides |
| `phase0/reports/figures/*.png` | Individual charts |

---

*Final results from LRC jobs 23747202–23747205, Jul 6 2026.*
