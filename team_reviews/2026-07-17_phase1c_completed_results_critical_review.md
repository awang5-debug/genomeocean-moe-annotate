# Phase 1C completed-results critical review

**Date:** 2026-07-17  
**Results commit:** `55ca916`  
**Executing code commit:** `9a1eecc`  
**Scope:** G1 geometry/retrieval, G2 residual probe, G3 DIAMOND reference, PCA diagnostics, UMAP/Leiden diagnostic, and final decision

## Overall verdict

The preregistered Phase 1C decision is **Fail**, and that decision is supported.

- **G1 is a strong negative:** PCA, larger ranks, variance-preserving retrieval, block balancing, and ablations do not rescue MoE kNN against BC3_aa.
- **G2 fails its superiority gate**, but should be described as “did not establish residual lift,” not “proved no residual value.” The estimated lift is small and positive, with a CI narrowly crossing zero.
- **G3’s qualitative ordering is compelling** (DIAMOND ≫ BC3 ≫ F7), but the G3 artifact is formally incomplete because 40.4% of queries have fewer than ten post-mask DIAMOND neighbors.
- Diagnostics consistently indicate that frozen F7 routing geometry is dominated by a GC/composition-associated organism axis and captures taxonomy more strongly than function.

The correct project conclusion is:

> These preregistered transformations did not make frozen GenomeOcean routing competitive for retrieval or establish a useful supervised sidecar on this panel. Stop tuning this same geometry as the primary annotation representation; either reframe the project or begin a genuinely new representation arm.

## G1 — geometry and retrieval

### Confirmatory result

`F7_pca20` versus BC3_aa, leave_genus · hard · broad:

| metric | F7-PCA20 | BC3 | paired Δ |
|--------|---------:|----:|---------:|
| hit@10 | 0.7537 | 0.8532 | **−0.0995** |
| 95% CI | | | **[−0.1118, −0.0875]** |
| precision@10 | | | **−0.1757** |
| global MRR | | | **−0.1640** |
| nDCG@10 | | | **−0.1781** |

All four query genomes favor BC3. The equal-genome Δ is −0.0995 with all four genome effects negative.

This is not a marginal failure. The primary gap is approximately ten hit@10 percentage points and every secondary metric points in the same direction.

### Rank question

The concern that PCA-20 might retain too little variance was valid:

- PCA-20 EVR: 0.277
- PCA-50 EVR: 0.401
- PCA-96 EVR: 0.534
- PCA-200 EVR: 0.734
- k80/k90/k95: 248/341/414

PCA-96 gives the best broad hit@10 among PCA ranks (0.7709), but still loses to BC3 by 0.0824. PCA-200 declines to 0.7638. Therefore insufficient PCA rank is not the main explanation for MoE’s failure.

PCA-20 remains a valid dimension-matched confirmatory control; the rank sensitivity appropriately shows that 20 is not optimal but that retaining more variance does not rescue the claim.

### Other geometry treatments

None helps enough:

- variance-preserving PCA-20: 0.7592;
- full F7: 0.7612;
- F2-PCA20: 0.7482;
- F5-PCA20: 0.7505;
- block-balanced F7-PCA20: 0.7509;
- best listed layer ablation: 0.7652.

This argues against simple explanations based on whitening, F5 dimensional dominance, or one harmful F2 layer block.

### Family result

Family retrieval is more decisively negative:

- F7-PCA20 hit@10: 0.0392;
- full F7: 0.0477;
- BC3: 0.3084;
- confirmatory family Δ: −0.2692, CI [−0.2796, −0.2581].

Precision, MRR, nDCG, macro-family summaries, and all four genome effects also favor BC3.

### Very-hard sensitivity

BC3 declines more under very_hard filtering, especially for family retrieval, but remains far ahead:

- broad: best PCA view 0.7701 versus BC3 0.8428;
- family: full F7 0.0415 versus BC3 0.2411.

MoE’s smaller decline should not be called remote-homology robustness: its absolute family performance is already near the floor.

### Scope limitation

G1 contains thousands of CDS but only **four query genomes**. CDS-level confidence intervals overstate the number of independent biological units. All four genome effects are negative, so the panel-specific result is convincing, but it does not justify universal genus-level claims.

## G2 — residual beyond BC3

Results:

| representation | macro-F1 | accuracy | balanced accuracy | MCC |
|----------------|---------:|---------:|------------------:|----:|
| BC3 | 0.1860 | 0.2610 | 0.2900 | 0.2258 |
| F7-PCA20 | 0.0726 | 0.1204 | 0.1264 | 0.0869 |
| BC3 + F7-PCA20 | 0.1908 | 0.2738 | 0.2854 | 0.2362 |

Primary Δ macro-F1 is **+0.0049**, CI **[−0.0003, +0.0105]**.

The preregistered superiority rule is not met, so G2 correctly has status **Fail**. However:

- the point estimate is positive;
- accuracy and MCC increase slightly;
- balanced accuracy decreases;
- the CI remains compatible with up to about +1.05 percentage points macro-F1.

The defensible language is:

> The preregistered balanced linear PCA-20 probe did not establish residual lift beyond BC3.

Do not say that all residual MoE information is absent. One fixed linear classifier and PCA-20 representation cannot test every possible nonlinear or class-specific residual effect. Conversely, the observed compatible benefit is small and does not justify a product sidecar.

Absolute broad macro-F1 is low for all methods, and the fixed 18-class fold metric includes rare/absent classes. Retain the locked result, but add pooled out-of-fold and per-class summaries only as descriptive follow-up.

## PCA/confounder diagnostics

PC1 is the clearest mechanistic result:

- EVR = 0.1063;
- correlation with GC = 0.985;
- adjusted genus η² = 0.894 atlas / 0.908 query;
- loading = 19.5% F2 / 80.5% F5.

PC2 associates with length (r=0.443), and PC3 also carries substantial atlas genus structure.

Interpret PC1 as a **GC/composition-associated organism axis**. In this panel, genome, genus, GC, codon usage, and taxonomy are confounded; this is not evidence of independent “taxonomy leakage.” It does explain why routing geometry can organize organisms while failing to organize function.

The PCA diagnostic pools 68,597 rows. Its report should explicitly account for:

- 46,698 atlas;
- 11,607 query;
- 10,292 calibration rows.

## UMAP/Leiden diagnostic

| view | AMI genus | AMI broad | median best-Pfam F1 | shuffle |
|------|----------:|----------:|--------------------:|--------:|
| BC3 | 0.291 | 0.146 | 0.0878 | 0.0398 |
| F7-PCA20 | 0.382 | 0.050 | 0.0393 | 0.0411 |

F7 has stronger genus clustering, much weaker broad-function clustering, and Pfam cluster F1 indistinguishable from its shuffle null. This coheres with the PCA result: organism/composition structure dominates functional structure.

This remains diagnostic, not causal or confirmatory. It uses one UMAP/Leiden parameterization and an 8,000-CDS subset.

## G3 — DIAMOND reference

Observed shared-pool results:

| method | hit@10 | precision@10 | MRR@10 |
|--------|-------:|-------------:|-------:|
| DIAMOND | 0.9177 | 0.6782 | 0.8816 |
| BC3 | 0.3084 | 0.0621 | 0.1614 |
| F7 | 0.0477 | 0.0059 | 0.0176 |

The ordering is biologically plausible and the gaps are very large. However, **3,072/7,597 queries have fewer than ten post-mask DIAMOND neighbors**, so G3 is correctly marked `incomplete_postmask_shortfall`.

Before comparative/publication wording:

1. Recover and archive `diamond_per_query.tsv`.
2. Separate queries with 1,000 raw hits from queries with fewer significant raw hits.
3. Report post-mask neighbor-count quantiles.
4. Determine whether more over-fetch helps or whether the DIAMOND significance threshold causes underfill.
5. Rerun with a prespecified exact-filter/sensitivity protocol if needed.

The current 0.9177 is best treated as provisional/lower-bound-like for a complete top-10 ranking. The qualitative conclusion that sequence search dominates F7 is unlikely to change.

## Decision memo wording

Overall **Fail** is correct.

Change:

> “no residual sidecar lift was detected”

to:

> “the preregistered linear PCA-20 sidecar probe did not establish residual lift.”

This preserves the gate while accurately reflecting G2’s positive but inconclusive estimate.

## Missing durable artifacts

The result commit contains the summary reports and figures, but not several files referenced by them:

- G1 broad/family per-query TSVs and atlas-ID manifests;
- G2 per-CDS OOF predictions and fold checkpoints;
- G3 shared query IDs and per-query diagnostics;
- UMAP embeddings;
- large feature/provenance artifacts needed to reproduce transforms.

The missing G1/G2/G3 per-query files also prevent the requested analysis of where MoE wins.

Before external review, archive a result manifest containing:

- durable artifact path or object-store URI;
- SHA-256;
- code commit;
- command/stage;
- software environment;
- panel/query/atlas hashes.

Large matrices need not be committed to Git, but referenced artifacts must be retrievable.

## Highest-value next analysis: where MoE helps

Do this as explicitly post-hoc, hypothesis-generating analysis:

1. G1 2×2 tables:
   - MoE-only hit;
   - BC3-only hit;
   - both;
   - neither.
2. Repeat for positive Δprecision@10, ΔMRR, and ΔnDCG.
3. Characterize wins by:
   - query genome/genus;
   - broad/family label;
   - GC and length;
   - family atlas support;
   - maximum query–atlas identity/coverage;
   - domain architecture;
   - PC1/routing entropy.
4. Export top-10 neighbor IDs/scores and manually inspect representative MoE-only and BC3-only cases.
5. For G2, compare OOF concat-versus-BC3 correctness and, preferably, predicted probabilities by genome/class.

Any discovered niche must be validated on new genomes. Do not promote a post-hoc winning slice to a claim on this panel.

## Recommended priorities

### Required before sharing

1. Correct the G2 wording in the decision report.
2. Restore/archive referenced per-query and ID artifacts with hashes.
3. Diagnose or rerun G3 underfill.
4. Replace numerical p-values printed as `0` with a lower-bound notation.
5. State that G1 has only four independent query genomes.

### Scientifically useful follow-up

1. MoE-win/harm query analysis.
2. G2 class/genome/probability analysis.
3. Atlas/training-only residualization of F7 against GC, followed by retrieval as a diagnostic.
4. If continuing, validate frozen conclusions on a preregistered broader panel.

### Do not do

- Do not continue searching many PCA ranks/reducers on the same panel.
- Do not reinterpret G2’s small positive estimate as a Pass.
- Do not call lower decline under very_hard a remote-homology win.
- Do not claim general annotation utility from four G1 query genomes.

## Final scientific assessment

Phase 1C is useful despite being negative. It identifies why the current representation fails:

1. routing geometry is strongly organized by GC/organism;
2. functional neighborhoods are weak, especially at Pfam-family resolution;
3. dimensionality reduction and block reweighting do not correct this;
4. a linear supervised concatenation shows at most a small unresolved increment;
5. sequence homology search remains vastly stronger.

The project should now shift from “can PCA rescue F7?” to either:

- a careful characterization of the limited cases where routing helps; or
- a new representation that explicitly removes composition/taxonomy effects and is trained/evaluated for function.
