# Phase 1C hardened commit — Follow-up review

**Date:** 2026-07-16
**Commit reviewed:** `00ef4ac` — `Harden Phase 1C geometry and residual evaluation`
**Audience:** Coder and science lead
**Parent review:** `team_reviews/2026-07-16_phase1c_geometry_scripts_critical_review.md`
**Preregistration:** `phase0/reports/phase1c_geometry_residual_preregistration.md`

## Executive verdict

Commit `00ef4ac` is a major improvement. The research program now largely matches the overarching goal, and the high-priority correctness defects from the parent review have been addressed.

The code is **scientifically runnable after a small runtime smoke test and two methodological clarifications**. It no longer needs a fundamental redesign.

The largest remaining risk is computational feasibility of repeated full SVDs, not a broken research question.

---

## Do the research questions answer the overarching goal?

| Question | What it establishes | Assessment |
|----------|----------------------|------------|
| **G1: PCA-F7 vs BC3 retrieval** | Could poor high-dimensional geometry explain F7’s loss? | **Direct and appropriate** |
| **G2: BC3+MoE classifier vs BC3** | Does routing contain residual supervised information beyond composition? | **Appropriate**, but supports a *supervised sidecar*, not automatically a retrieval sidecar |
| **G3: DIAMOND reference** | Where do F7/BC3 sit relative to sequence search? | **Good product context** |
| **RQ-D: UMAP/Leiden** | What taxonomy/function structure exists in the features? | **Good diagnostic**, correctly not a Pass gate |

Together these address:

- **Replace BC3?** → G1
- **Add value beside BC3?** → G2
- **Should sequence search remain primary?** → G3
- **What does routing encode?** → RQ-D

This is well aligned with the intended **replace / sidecar / cede** decision.

---

## Important fixes now implemented correctly

1. **G2 preprocessing is fold-specific** from raw F2/F5 through standardization and PCA.
2. The balanced logistic model is applied identically to BC3, MoE, and concat.
3. Broad is the only confirmatory G2 endpoint; automatic family switching was removed.
4. DIAMOND/F7/BC3 use an exact shared query intersection.
5. DIAMOND applies family-support filtering, over-fetches 1000 hits, and records post-mask shortfalls.
6. DIAMOND is described as a sequence-search **reference**, not a ceiling.
7. RQ-D now uses true AMI, UMAP-15D, and actual Leiden.
8. Pfam cluster F1 and shuffled null are present.
9. Missing/underpowered results cannot silently become Fail.
10. PCA models and fit-row hashes are saved.
11. Ablation names correctly state that only F2 layer blocks are removed.
12. Workflow stages can be rerun independently.

---

## Remaining issues before the full LRC run

## 1. PCA computation may be unnecessarily expensive

`fold_f7_pca20()` performs a full NumPy SVD on approximately tens of thousands of rows × 812 dimensions for every held-out genome. This is about 20 large SVDs.

`36_build_reduced_views.py` also recomputes the F7 SVD separately for PCA ranks 20, 50, and 96.

### Risk

The G2 stage may exceed the 12-hour allocation or consume most of the job before the classifier runs.

### Recommended fix / preflight

Before the full job:

1. Time one complete G2 fold.
2. Prefer sklearn randomized PCA for G2:
   - `n_components=20`;
   - fixed `random_state`;
   - solver locked before seeing results.
3. In `36`, fit PCA-96 once and derive ranks 20 and 50 by slicing the first components, rather than running three complete SVDs.

If retaining exact SVD, document expected runtime from the one-fold smoke test.

## 2. Clarify what a G2 Pass means

G2 uses a supervised classification head. The original product path is kNN retrieval.

Therefore:

- G1 Fail + G2 Pass means **routing has residual supervised value beside BC3**.
- It does **not** establish that the current retrieval annotator should ship with a MoE sidecar.

### Recommended wording

Use:

> “G2 Pass supports development of a supervised MoE sidecar.”

Avoid:

> “MoE sidecar role established.”

unless a product-specific sidecar is subsequently implemented and evaluated.

## 3. Lock and describe diagnostic parameters

The RQ-D defaults are:

- Leiden resolution = 1.0;
- n_neighbors = 30;
- max sample = 8000;
- broad-stratified sample;
- only family-labeled, broad-evaluable CDS.

Junho used a lower Leiden resolution (~0.1). Resolution strongly affects cluster count and median Pfam F1.

Because RQ-D is diagnostic, using 1.0 is not inherently wrong, but it must be locked before seeing results.

### Required report clarification

State that RQ-D metrics apply to the **family-labeled CDS subset**, not the full 70k panel and not non-coding RNA classes.

## 4. Check classifier convergence

G2 performs approximately 60 logistic fits (20 folds × 3 representations). sklearn can emit `ConvergenceWarning` and still return predictions.

### Recommended fix

- Capture `ConvergenceWarning`.
- Record convergence status per fold / method.
- Fail or mark the stage incomplete if confirmatory models do not converge.
- Do not interpret a weak concat result as biological failure if optimization failed.

## 5. Make DIAMOND ranking robust

The DIAMOND parser currently relies on DIAMOND’s output order.

### Recommended fix

Retain each hit’s bitscore and explicitly sort targets by descending bitscore per query before hard exclusions and top-10 selection.

This is a robustness improvement; DIAMOND normally emits score-ranked hits, but the code should not rely on an implicit ordering assumption.

---

## Metrics assessment

### G1 retrieval

Appropriate and consistent with prior phases:

- binary hit@10 (primary);
- precision@10;
- MRR;
- paired per-query Δ;
- bootstrap 95% CI;
- sign test;
- n≥500 power floor.

### G2 residual probe

Appropriate after the fixes:

- fixed-class macro-F1 (primary);
- accuracy;
- balanced accuracy;
- MCC;
- per-class precision / recall / F1;
- per-CDS out-of-fold predictions;
- paired bootstrap over held-out genome folds.

The report correctly warns that approximately 20 bootstrap units provide limited resolution.

### G3 sequence-search reference

Appropriate when reported descriptively on the exact shared query set:

- family hit@10;
- precision@10;
- MRR;
- post-mask neighbor diagnostics;
- paired CI support before comparative wording.

### RQ-D

Appropriate as diagnostic only:

- true AMI(genus);
- true AMI(broad);
- median cluster-best-Pfam F1;
- Pfam shuffle null;
- optional silhouette;
- 2-D map for interpretation.

---

## Test verification

The coder reported:

- 17 focused tests passed;
- 47 unaffected Phase 0 tests passed.

Independent check in the current Dori environment:

- `phase0/tests/test_geometry_residual_views.py`: **15 passed**.
- Full Phase 0 collection was blocked by a pre-existing import-path error in `test_routing_pooling_keys.py`:
  `ModuleNotFoundError: eval_expert_specialization`.

That collection issue does not appear to originate in commit `00ef4ac`. The new focused coverage is substantially better than the original five tests.

---

## Recommended LRC execution

Run stages separately rather than relying on one uninterrupted 12-hour job:

```bash
PHASE1C_STAGES=views,g1 sbatch submit/p0a/run_geometry_residual_phase1c.sh
PHASE1C_STAGES=g2 sbatch submit/p0a/run_geometry_residual_phase1c.sh
PHASE1C_STAGES=diagnostic,g3 sbatch submit/p0a/run_geometry_residual_phase1c.sh
PHASE1C_STAGES=decision sbatch submit/p0a/run_geometry_residual_phase1c.sh
```

Before the full G2 submission, benchmark one fold or optimize PCA.

### Expected decision interpretation

| Result | Defensible conclusion |
|--------|------------------------|
| G1 Pass | PCA geometry can rescue retrieval; science-lead review, no automatic P0-B |
| G1 Fail, G2 Pass | MoE may provide supervised residual features beside BC3 |
| G1 Fail, G2 Fail | Geometry does not rescue kNN and no residual probe lift is detected |
| G3 DIAMOND strong | Traditional sequence search remains the appropriate label engine/reference |
| RQ-D positive clusters | Supports coarse routing structure only; cannot override G1/G2 |

---

## Final verdict

| Component | Readiness |
|-----------|-----------|
| G1 PCA/retrieval | **Ready** |
| Structured ablations | **Ready** |
| G2 residual probe | **Methodologically ready; benchmark/optimize SVD first** |
| RQ-D UMAP/Leiden | **Ready after parameters are explicitly locked** |
| G3 DIAMOND reference | **Ready; explicit bitscore sort recommended** |
| Decision logic | **Ready** |
| Full LRC workflow | **Run by stage; do not rely on a single monolithic submission** |

Commit `00ef4ac` now forms a coherent and defensible Phase 1C program. The remaining concerns are mainly runtime, precise interpretation of a G2 Pass, and a few robustness/reporting details—not fundamental design flaws.
