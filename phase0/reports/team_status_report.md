# MoE Retrieval Annotator — Team Status Report

**Date:** 2026-07-13 (Phase 1 closeout)  
**Branch:** `retrieval-based-pipeline-awang`  
**Science tip (LRC results):** `b7d89e2`  
**LRC path:** `/global/scratch/users/awang5/genomeocean-moe-j`  
**Compared to:** Team report of **2026-07-09** (Phase 0 closeout)

---

## Executive summary (30 seconds)

We completed the **pre-registered Phase 1** program on the same **20-genome panel** (70,120 CDS metadata rows). The Phase 1 question was whether MoE routing could beat the amino-acid composition control **BC3_aa** once we (i) replaced whole-CDS mean pooling with localization-aware pooling, (ii) evaluated at **HMMER Pfam family** resolution, and (iii) tested **multidomain Pfam-component** recovery on fusion-style proteins.

**Result:** MoE routing still loses to **BC3_aa** on every primary paired endpoint.

| Endpoint | Setting | MoE vs BC3_aa (paired) |
|----------|---------|------------------------|
| Broad (best pooling = `F7_tertile`) | leave_genus · hard | **−8.41 pp** |
| Family (HMMER Pfam) | leave_genus · hard | **−21.37 pp** (95% CI [−22.25, −20.47]) |
| Multidomain (full Pfam-component hit@10) | leave_genus · hard | **−20.37 pp** (95% CI [−21.88, −18.88]) |

**Verdict:** This is a supported **negative result** for the frozen GenomeOcean MoE as a replacement for composition on functional retrieval under our preregistered controls. **Do not expand to P0-B genomes.** Next work should change the scientific bet (new representation, composition-weak regimes, or honest product reframing)—not additional pooling on the same labels.

---

## How this report progresses from last Monday (Jul 9)

| Topic | Jul 9 (Phase 0) | Jul 13 (Phase 1) |
|-------|-----------------|------------------|
| Primary claim tested | Mean-pooled F7 vs BC3 on **broad** | Same + **pooling**, **family**, **multidomain** |
| Best MoE vs BC3 (broad, leave_genus·hard) | F7 **−9.20 pp** | Best pooling **−8.41 pp** (`F7_tertile`) |
| Window / localization | F9 windows **negative** | Tertile / slide_max: **under +1 pp** vs mean F7 |
| Family labels | Not evaluated (GFF Pfam empty) | HMMER Pfam: MoE **−21.37 pp** |
| Multidomain | Schema / planned only | 20,667 eval-eligible CDS; MoE **−20.37 pp** on full hit@10 |
| Hybrid F7+BC3 | Inconclusive (CI crosses 0) | Still out of product path |
| Go / no-go to scale | Deferred to Phase 1 signal | **No-go** under preregistration |

![Progression vs Phase 0](figures/fig9_phase_progress.png)

*Figure. Paired Δ (MoE − BC3_aa) in percentage points across Phase 0 and Phase 1 endpoints. Negative values mean MoE loses to composition. Phase 1 did not reverse the Phase 0 negative; family and multidomain gaps are larger than the Phase 0 broad gap.*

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
| HMMER multidomain (`multi_distinct`, eval-eligible) | **20,667** |
| Family eval queries (leave_genus · hard) | **9,891** |
| Multidomain scored queries (leave_genus · hard) | **3,368** |

![CDS per genome](figures/fig5_cds_per_genome.png)

*Figure. Annotated CDS counts per genome in the fixed Phase 0/1 evaluation panel (manifest `n_cds_annotated`). Range 1,529–8,199 CDS per genome.*

---

## 3. Evaluation definitions (for team questions)

1. **Split (`leave_genus`):** the query’s genus is absent from the atlas, so neighbors cannot be same-genus near-duplicates by construction.
2. **Identity (`hard`):** atlas members in the same MMseqs2 **cluster_70** as the query are removed before kNN.
3. **retrieval@10 (binary hit):** for each query, retrieve the top-10 remaining atlas neighbors; score 1 if **any** neighbor shares the target label (broad category or primary Pfam).
4. **Multidomain component recall@10:** fraction of the query’s distinct HMMER Pfam domains recovered in the **union** of domains from its top-10 neighbors; **full hit** = recall 1.0.
5. **Paired comparison:** query-aligned MoE vs BC3_aa differences with bootstrap 95% CI and sign test (pre-registered win requires CI lower bound > 0 and sign p < 0.05).

---

## 4. Phase 0 reminder (context for Phase 1)

Last Monday we reported that whole-CDS **mean F7** loses to BC3_aa by about **9 pp** on cross-genus hard retrieval, F9 windows do not help, and hybrid F7+BC3 is inconclusive.

![Phase 0 MoE vs BC3](figures/fig3_moe_vs_bc3_final.png)

*Figure. Phase 0 baseline on leave_genus: F7 remains about 8–9 percentage points below BC3_aa under hard and very_hard identity masking.*

Phase 1 asked whether **better pooling** or **finer / multi-domain labels** would reverse that comparison.

---

## 5. Phase 1A — Pooling ablations (broad labels)

**Hypothesis:** Mean pooling washes out localized routing signal. We therefore re-extracted and evaluated max, mean+max, tertile (5′ / mid / 3′ thirds), and sliding-window max over 300 bp windows.

**Setting:** leave_genus · hard · broad@10 (same primary axis as Phase 0). Source: `pooling_ablation_summary.md` (2026-07-10).

![Pooling ablation](figures/fig6_pooling_ablation.png)

*Figure. All MoE pooling views remain below BC3_aa. Best MoE view is F7_tertile (0.7691), only +0.79 pp over mean F7 and still −8.41 pp versus BC3_aa.*

| View | broad@10 | Δ vs mean F7 | Δ vs BC3_aa |
|------|----------:|-------------:|------------:|
| BC3_aa | 0.8532 | +9.20 pp | — |
| **F7_tertile** | **0.7691** | **+0.79 pp** | **−8.41 pp** |
| F7_max | 0.7669 | +0.57 pp | −8.63 pp |
| F7_meanmax | 0.7648 | +0.36 pp | −8.85 pp |
| F7_slide_max | 0.7632 | +0.20 pp | −9.01 pp |
| F7 (mean) | 0.7612 | — | −9.20 pp |

**Interpretation:** Localization-aware pooling produces a real but small gain. It does **not** clear the composition baseline on broad labels.

---

## 6. Phase 1B — Family labels (HMMER Pfam)

GFF Dbxref Pfam coverage on this panel is **zero**, so family evaluation used **HMMER Pfam** labels written for eligible atlas and query CDS.

**Setting:** leave_genus · hard · exact primary Pfam retrieval@10 · n = 9,891 scored queries. Source: `family_retrieval_diagnostics.md` (job `23951348`).

| View | Length-bin–weighted family@10 | Paired Δ vs BC3_aa |
|------|------------------------------:|-------------------:|
| F7 (mean) | 0.0433 | **−0.2137** |
| BC3_aa | 0.2570 | — |

Paired 95% CI **[−0.2225, −0.2047]**; wins/losses/ties = 134 / 2248 / 7509; sign-test p ≈ 0.

![Family and multidomain](figures/fig7_family_and_multidomain.png)

*Figure. Left: family / Pfam retrieval@10. Right: multidomain full Pfam-component hit@10. Both panels show large MoE deficits versus BC3_aa; paired confidence intervals exclude zero.*

**Interpretation:** Moving to finer labels does **not** favor MoE. Absolute hit rates fall for both methods (expected under exact Pfam matching and hard cross-genus controls), but composition retains a larger advantage than on broad labels.

---

## 7. Phase 1 — Multidomain Pfam-component retrieval

**Design:** after correcting eligibility (distinct version-stripped Pfams; broad YAML is too sparse for ≥2 broad components), score `multi_distinct` proteins with ≥2 distinct HMMER Pfam accessions. Primary metric = Pfam **component recall@10**; paired win metric = **full component hit@10**. Source: `multidomain_eval_summary.md` (jobs `23952104`–`23952109`).

| View | component_recall@10 | full_component_hit@10 |
|------|--------------------:|----------------------:|
| **BC3_aa** | **0.2868** | **0.2375** |
| F7 | 0.0551 | 0.0338 |
| F7_slide_max | 0.0546 | 0.0336 |
| F7_tertile | 0.0526 | 0.0327 |

Paired F7 − BC3_aa on full hit: **−0.2037**, 95% CI **[−0.2188, −0.1888]**, wins/losses/ties = 39 / 725 / 2604, p ≈ 0 (n = 3,368).

![Multidomain recall](figures/fig8_multidomain_component_recall.png)

*Figure. Composition recovers a much larger share of query Pfam domains from top-10 neighbors than any MoE pooling view. Tertile and slide_max do not improve on mean F7.*

**Interpretation:** The multidomain localization product claim is not supported under pre-registered paired testing on this panel.

---

## 8. Annotator and pipeline status

| Deliverable | Status |
|-------------|--------|
| Pooling views `F7_max` / `meanmax` / `tertile` / `slide_max` | Extracted and evaluated on broad |
| Annotator v2 (`query_moe_v2_F7.tsv`) | Produced (broad + family fields with abstain) |
| HMMER `domain_architecture.tsv` + `family_labels_hmmer.tsv` | Complete (~11.5 h wall) |
| Family retrieval diagnostics | Complete (negative vs BC3_aa) |
| Multidomain labels + eval summary | Complete (20,667 eval-eligible; negative vs BC3_aa) |
| Phase 1 validation report | Complete |

---

## 9. Weaknesses and limitations (state upfront)

1. **Composition is a strong confounder on this label set.** Broad categories and many Pfam neighborhoods correlate with amino-acid usage; BC3_aa is nearly purpose-built for that geometry.
2. **Routing may be the wrong inductive bias for functional homology.** Expert-choice fingerprints summarize how GenomeOcean processes DNA, not chemistry or domain identity directly.
3. **Pooling was not the main failure mode.** Gains under +1 pp versus mean F7 cannot explain a 9–21 pp deficit to BC3_aa.
4. **Family and multidomain absolute rates are low for everyone.** That is expected for exact Pfam matching under hard cross-genus controls; the *relative* MoE gap still widens.
5. **Panel scope remains 20 genomes.** Negatives are well supported *here*; they do not prove impossibility on other taxa or tasks, but they block scaling under the preregistration.
6. **GFF Pfam was unusable** on this panel; HMMER became the family and multidomain ground truth. That is scientifically finer, but computationally heavy (~11 h).
7. **Broad-rule Pfam dictionaries are sparse** (~20 accessions in YAML). Multidomain metrics therefore use Pfam components rather than multi-broad composites (documented in the preregistration update).
8. **F6/F8 hidden states and representation repair were out of Phase 1 scope** by design (leakage risk / new training).

---

## 10. Conclusions

| Finding | Implication |
|---------|-------------|
| Best pooling still loses ~8.4 pp on broad | Aggregation tweaks do not unlock MoE over composition |
| Family retrieval loses ~21.4 pp | Finer labels do not reverse the comparison |
| Multidomain loses ~20.4 pp on full hit@10 | Localization product claim not supported |
| Pipeline is trustworthy | Failures are scientific, not engineering incompleteness |
| Go / no-go | **Stay on 20 genomes** |

---

## 11. Proposed next steps (pick one primary bet)

1. **Share this closeout** (HTML / PPTX / PDF) as the Phase 1 record with the team.
2. **Do not** run P0-B genome expansion or further pooling-primary campaigns on the same endpoints.
3. Choose **one** follow-up:
   - **A. Product reframing** — MoE as coding / OOD / abstain channel; composition or traditional tools for labels. Lowest cost; matches evidence.
   - **B. Regime where composition is weak** — short fragments, remote homology, or hypothetical-but-evidenced niches with head-to-head versus HMMER (Final Plan traditional-tool regimes). Medium cost; reuses the pipeline.
   - **C. One hidden-state probe (F6/F8)** — only with a leakage audit and a pre-registered win criterion. Medium–high cost; last “same frozen MoE” shot on retrieval.
   - **D. Representation repair / MoE training** — Final Plan “fail → revise.” New project scope; not a Phase 1 patch.

**Recommendation:** Close Phase 1 as a valid negative, then choose **A or B** unless stakeholders explicitly fund a controlled F6/F8 test (**C**).

---

## 12. Regenerate this report

```bash
cd /path/to/genomeocean-moe-j
module load python/3.11.0-2iadih5   # or: source phase0/p0a/env.sh
python phase0/reports/build_team_report.py
```

| Output | Use |
|--------|-----|
| `phase0/reports/team_status_report.html` | Browser / email — figures embedded; Print → Save as PDF |
| `phase0/reports/team_status_report.pptx` | PowerPoint / Google Slides |
| `phase0/reports/figures/*.png` | Individual charts |

---

*Phase 0 jobs 23747202–23747205 (Jul 6). Phase 1 pooling, family, multidomain, and validation through LRC jobs 23835430–23952110 (Jul 10–13). Science tip `b7d89e2`.*
