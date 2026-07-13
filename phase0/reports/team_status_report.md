# MoE Retrieval Annotator — Team Status Report

**Date:** 2026-07-13 (Phase 1 closeout)  
**Branch:** `retrieval-based-pipeline-awang` · tip `b7d89e2`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**Compared to:** Team report of **2026-07-09** (Phase 0 closeout)

---

## Executive summary (30 seconds)

We completed the **pre-registered Phase 1** program on the same **20-genome panel** (~70k CDS): localization-aware **pooling**, **HMMER Pfam family** retrieval, **MoE annotator v2**, and **multidomain Pfam-component** retrieval.

**Result:** MoE routing still loses to the amino-acid composition control **BC3_aa** on every primary endpoint.

| Endpoint | Setting | MoE vs BC3_aa |
|----------|---------|---------------|
| Broad (best pooling = `F7_tertile`) | leave_genus · hard | **−8.4 pp** |
| Family (HMMER Pfam) | leave_genus · hard | **−21.4 pp** |
| Multidomain (full Pfam-component hit@10) | leave_genus · hard | **−20.4 pp** |

**Verdict:** Supported **negative** for this frozen MoE as a replacement for composition on functional retrieval. **Do not expand to P0-B genomes.** Next work should change the scientific bet (new representation, new regime, or honest product reframing)—not more pooling on the same labels.

---

## How this report progresses from last Monday (Jul 9)

| Topic | Jul 9 (Phase 0) | Jul 13 (Phase 1) |
|-------|-----------------|------------------|
| Primary claim tested | Mean-pooled F7 vs BC3 on **broad** | Same + **pooling**, **family**, **multidomain** |
| Best MoE vs BC3 (broad, leave_genus·hard) | F7 **−9.2 pp** | Best pooling **−8.4 pp** (tertile) |
| Window / localization | F9 windows **negative** | Tertile / slide_max: **under +1 pp** vs mean F7 |
| Family labels | Not evaluated (GFF Pfam empty) | HMMER Pfam: MoE **−21.4 pp** |
| Multidomain | Schema / planned only | 20,667 eval-eligible; MoE **−20.4 pp** |
| Hybrid F7+BC3 | Inconclusive (CI crosses 0) | Still out of product path |
| Go / no-go to scale | Deferred to Phase 1 signal | **No-go** under preregistration |

![Progression vs Phase 0](figures/fig9_phase_progress.png)

*Figure. Paired Δ (MoE − BC3_aa) in percentage points. All bars remain strongly negative after Phase 1.*

---

## 1. Project goal (unchanged)

| What we build | What we do *not* ship as the MoE product |
|---------------|----------------------------------------|
| kNN annotator from **MoE routing / pooling views** | BC3_aa as the default “MoE” feature |
| Calibrated selective prediction (abstain when unsure) | Claiming MoE beats composition without paired evidence |
| Honest controls on leave_genus · hard identity | Scaling genomes before a pre-registered win |

**BC3_aa** remains a **20-dimensional amino-acid composition control**, not part of the MoE product story.

---

## 2. Data corpus (unchanged panel)

| Metric | Value |
|--------|------:|
| Genomes | **20** (18 bacteria + 2 archaea) |
| CDS metadata rows | **70,120** |
| HMMER multidomain (`multi_distinct`) | **20,667** eval-eligible |
| Family eval queries (leave_genus·hard) | **9,891** |
| Multidomain scored queries | **3,368** |

![CDS per genome](figures/fig5_cds_per_genome.png)

*Figure. Annotated CDS counts per genome in the fixed Phase 0/1 evaluation panel.*

---

## 3. Phase 0 reminder (context for Phase 1)

Last Monday we reported that whole-CDS **mean F7** loses to BC3_aa by about **9 pp** on cross-genus hard retrieval, F9 windows do not help, and hybrid F7+BC3 is inconclusive.

![Phase 0 MoE vs BC3](figures/fig3_moe_vs_bc3_final.png)

*Figure. Phase 0 baseline on leave_genus: F7 remains ~8–9 pp below BC3_aa under hard and very_hard identity masking.*

Phase 1 asked whether **better pooling** or **finer / multi-domain labels** would reverse that comparison.

---

## 4. Phase 1A — Pooling ablations (broad labels)

**Hypothesis:** Mean pooling washes out localized routing signal. Test max, mean+max, tertile (5′/mid/3′), and sliding-window max over 300 bp windows.

**Setting:** leave_genus · hard · broad@10 (same primary axis as Phase 0).

![Pooling ablation](figures/fig6_pooling_ablation.png)

*Figure. All MoE pooling views remain below BC3_aa. Best MoE view is F7_tertile (0.769), only +0.8 pp over mean F7 and still −8.4 pp vs BC3_aa.*

| View | broad@10 | Δ vs mean F7 | Δ vs BC3_aa |
|------|----------:|-------------:|------------:|
| BC3_aa | 0.8532 | +9.20 pp | — |
| **F7_tertile** | **0.7691** | **+0.79 pp** | **−8.41 pp** |
| F7_max | 0.7669 | +0.57 pp | −8.63 pp |
| F7_meanmax | 0.7648 | +0.36 pp | −8.85 pp |
| F7_slide_max | 0.7632 | +0.20 pp | −9.01 pp |
| F7 (mean) | 0.7612 | — | −9.20 pp |

**Interpretation:** Localization-aware pooling is real but small. It does **not** clear the composition baseline.

---

## 5. Phase 1B — Family labels (HMMER Pfam)

GFF Dbxref Pfam coverage on this panel is **zero**, so family evaluation used **HMMER Pfam** labels on eligible CDS (atlas + query).

**Setting:** leave_genus · hard · exact primary Pfam retrieval@10 · n = 9,891.

| View | Approximate family@10 | Paired Δ vs BC3_aa |
|------|----------------------:|-------------------:|
| F7 (mean) | ~0.043 | **−0.2137** |
| BC3_aa | ~0.257 | — |

Paired 95% CI **[−0.2225, −0.2047]**; sign test p ≈ 0.

![Family and multidomain](figures/fig7_family_and_multidomain.png)

*Figure. Left: family/Pfam retrieval. Right: multidomain full-component hit. Both show large MoE deficits vs BC3_aa with paired CIs excluding zero.*

**Interpretation:** Moving to finer labels did **not** favor MoE. Absolute accuracy falls for both methods, but composition retains a larger advantage.

---

## 6. Phase 1 — Multidomain Pfam-component retrieval

**Design (after label fix):** score `multi_distinct` proteins with ≥2 distinct HMMER Pfam accessions. Primary metric = Pfam **component recall@10**; paired win metric = **full component hit@10**.

| View | component_recall@10 | full_component_hit@10 |
|------|--------------------:|----------------------:|
| **BC3_aa** | **0.2868** | **0.2375** |
| F7 | 0.0551 | 0.0338 |
| F7_slide_max | 0.0546 | 0.0336 |
| F7_tertile | 0.0526 | 0.0327 |

Paired F7 − BC3_aa on full hit: **−0.2037**, 95% CI **[−0.2188, −0.1888]**, p ≈ 0 (n = 3,368).

![Multidomain recall](figures/fig8_multidomain_component_recall.png)

*Figure. Composition recovers a much larger share of query Pfam domains from top-10 neighbors than any MoE pooling view.*

**Interpretation:** The “multi-domain localization” product bet also fails under pre-registered paired testing. Tertile and slide_max do not help on this regime either.

---

## 7. Annotator and pipeline status

| Deliverable | Status |
|-------------|--------|
| Pooling views `F7_max` / `meanmax` / `tertile` / `slide_max` | Extracted and evaluated |
| Annotator v2 (`query_moe_v2_F7.tsv`) | Produced |
| HMMER `domain_architecture.tsv` + `family_labels_hmmer.tsv` | Complete (~11.5 h wall) |
| Family retrieval diagnostics | Complete (negative) |
| Multidomain summary | Complete (negative) |
| Phase 1 validation report | Complete |

---

## 8. Weaknesses and limitations (say upfront)

1. **Composition is a strong confounder on this label set.** Broad categories and many Pfam neighborhoods correlate with amino-acid usage; BC3_aa is nearly purpose-built for that geometry.
2. **Routing may be the wrong inductive bias for functional homology.** Expert-choice fingerprints summarize how GenomeOcean processes DNA, not chemistry or domain identity directly.
3. **Pooling was not the main failure mode.** Gains under +1 pp vs mean F7 cannot explain a 9–21 pp deficit.
4. **Family and multidomain absolute rates are low for everyone.** That is expected for exact Pfam matching under hard cross-genus controls; the *relative* MoE gap still widens.
5. **Panel scope is still 20 genomes.** Negatives are well-supported *here*; they do not prove impossibility on other taxa or tasks—but they block scaling under the preregistration.
6. **GFF Pfam was unusable**; HMMER became the family/MD ground truth. That is scientifically finer, but computationally heavy (~11 h).
7. **Broad-rule Pfam dictionaries are sparse** (~20 accessions). Multidomain therefore uses Pfam components, not multi-broad composites—documented in the preregistration amendment.
8. **F6/F8 hidden states and representation repair were out of Phase 1 scope** by design (leakage / new training).

---

## 9. Conclusions

| Finding | Implication |
|---------|-------------|
| Best pooling still loses ~8 pp on broad | Aggregation tweaks do not unlock MoE over composition |
| Family retrieval loses ~21 pp | Finer labels do not reverse the comparison |
| Multidomain loses ~20 pp | Localization product claim not supported |
| Pipeline is trustworthy | Failures are scientific, not “engineering incompleteness” |
| Go / no-go | **Stay on 20 genomes** |

---

## 10. Proposed next steps (pick one primary bet)

Recommended order for team discussion:

1. **Write / share this closeout** as the Phase 1 record (HTML + PPTX).
2. **Do not** run P0-B genome expansion or further pooling-primary campaigns.
3. Choose **one** follow-up:
   - **A. Product reframing** — MoE as coding / OOD / abstain channel; composition (or traditional tools) for labels. Lowest cost; matches evidence.
   - **B. Regime where composition is weak** — short fragments, remote homology, or hypothetical-but-evidenced niches with head-to-head vs HMMER (Final Plan T-regimes). Medium cost; reuses pipeline.
   - **C. One hidden-state probe (F6/F8)** — only with leakage audit and a pre-registered win criterion. Medium–high cost; last “same frozen MoE” shot.
   - **D. Representation repair / MoE training** — Final Plan “fail → revise.” New project scope; not a Phase 1 patch.

**Recommendation:** Close Phase 1 as a valid negative, then choose **A or B** unless stakeholders explicitly fund a controlled F6/F8 test (**C**).

---

## 11. Regenerate this report

```bash
cd /path/to/genomeocean-moe-j
source phase0/p0a/env.sh
python phase0/reports/build_team_report.py
```

| Output | Use |
|--------|-----|
| `phase0/reports/team_status_report.html` | Browser / email — figures embedded; Print → Save as PDF |
| `phase0/reports/team_status_report.pptx` | PowerPoint / Google slides |
| `phase0/reports/figures/*.png` | Individual charts |

---

*Phase 0 jobs 23747202–23747205 (Jul 6). Phase 1 pooling / family / multidomain / validation through LRC jobs 23835430–23952110 (Jul 10–13). Code tip `b7d89e2`.*
