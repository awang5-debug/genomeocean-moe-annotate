# Phase 1C geometry / residual scripts — Critical review

**Date:** 2026-07-16
**Audience:** Coder and science lead
**Branch:** `retrieval-based-pipeline-awang`
**Scope:** Uncommitted Phase 1C scripts `36`–`42`, integration changes, submit job, preregistration, and tests
**Parent plan:** `team_reviews/2026-07-15_geometry_residual_advisor_methods_plan.md`
**Preregistration:** `phase0/reports/phase1c_geometry_residual_preregistration.md`

## Executive summary

The overall program is scientifically rational:

1. test whether dimensionality / geometry harmed F7 kNN;
2. perform interpretable F2/F5 and layer-block ablations;
3. test whether MoE adds predictive value beside BC3;
4. use unsupervised maps only as diagnostics;
5. compare against a traditional sequence-search reference.

The PCA/retrieval core is the strongest part. However, the current implementation is **not ready for a final LRC scientific run**. `39_probe_beyond_bc3.py`, `40_routing_umap_leiden_report.py`, `41_geometry_residual_decision.py`, and `42_diamond_family_ceiling.py` contain methodological or naming defects that could yield misleading conclusions.

**Recommendation:** Fix the high-priority issues below, add focused tests, then run LRC. Do not interpret current outputs from these scripts as confirmatory.

## What was checked

| Area | Files |
|------|-------|
| PCA | `phase0/lib/pca_numpy.py`, `36_build_reduced_views.py` |
| Ablations | `37_build_ablated_views.py` |
| Retrieval summary | `38_geometry_retrieval_summary.py` |
| Residual probe | `39_probe_beyond_bc3.py` |
| Unsupervised diagnostic | `40_routing_umap_leiden_report.py` |
| Decision | `41_geometry_residual_decision.py` |
| Traditional reference | `42_diamond_family_ceiling.py` |
| Integration | `moe_feature_store.py`, `08_retrieval.py` |
| Submit | `submit/p0a/run_geometry_residual_phase1c.sh` |
| Tests | `phase0/tests/test_geometry_residual_views.py` |

Syntax checks passed. Existing Phase 1C tests passed: **5/5**. Those tests cover PCA shape/NaN handling, loading new views, ablation index ranges, atlas-only PCA selection, and one G2-only decision case. They do not cover the main defects below.

---

## What is good

### PCA / retrieval design

- `F7_pca20` is locked before looking at PCA-50/96, reducing best-of-N bias.
- PCA is fitted on eligible `leave_genus` atlas rows, not on the G1 query rows.
- PCA provenance records dimensions, finite atlas rows, EVR, and commit.
- New feature views are integrated into `MoEFeatures` and receive finite-row filtering in `08_retrieval.py`.
- `38_geometry_retrieval_summary.py` uses paired per-query comparisons, bootstrap CIs, sign tests, hit@10, precision@10, and MRR.

### Scientific guardrails

- UMAP/clustering is explicitly labeled diagnostic.
- Alternative PCA ranks and ablations remain supporting/exploratory.
- G3 does not determine a MoE Pass.
- The decision memo says no automatic P0-B scale-up.

### Ablation concept

- F2-only vs F5-only is interpretable.
- Early vs late routing blocks are a reasonable first sensitivity test.
- Noise sweeps are exploratory rather than confirmatory.

---

## High-priority defects

## 1. DIAMOND is not evaluated on the same pool as F7 / BC3

**File:** `42_diamond_family_ceiling.py`

The preregistration says G3 uses the same query pool and HMMER family labels. The implementation does not guarantee that.

### Problems

1. The retrieval pipeline filters family atlas members using `min_family_atlas >= 5`; DIAMOND only requires a non-empty family label.
2. DIAMOND queries are all eligible `leave_genus=query` rows with a family label, whereas the F7/BC3 TSV may contain a different scored set.
3. F7 and BC3 means are calculated independently from all matching rows in the retrieval TSV, not on the intersection with DIAMOND-scored query IDs.
4. No paired DIAMOND-vs-F7/BC3 statistics are reported.

### Required fix

- Reuse `filter_atlas_by_label_count(..., min_count=5)`.
- Build one canonical query-ID set shared by DIAMOND, F7, and BC3.
- Score and report all methods on the exact query intersection.
- Report n for every method and paired per-query deltas (descriptive CIs are useful even though G3 is not a MoE gate).

## 2. DIAMOND can be underestimated after hard exclusions

DIAMOND returns at most `max(50, topk*5)` targets, then the code removes same-`cluster_70` hits. If many of the first 50 are excluded, fewer than ten candidates remain even though valid lower-ranked candidates exist.

### Required fix

- Over-fetch substantially (e.g. 500–1000) or use a validated iterative strategy.
- Record `n_raw_hits`, `n_excluded`, and `n_postmask_neighbors` per query.
- Report how many queries have fewer than ten post-mask neighbors.
- Do not call the result a fair top-10 comparison until this diagnostic is clean.

## 3. “DIAMOND ceiling” is an overstatement

DIAMOND blastp is a **traditional sequence-search baseline/reference**, not a mathematical or biological ceiling. It can miss remote or domain-level relationships.

### Required fix

Rename:

- script/report language: `DIAMOND family reference` or `DIAMOND sequence-search baseline`;
- Claim G3 narrative: “traditional placement,” not “ceiling.”

The filename may remain for compatibility, but the report title and claims should be scientifically precise.

## 4. DIAMOND metric names are hard-coded to 10

The CLI accepts arbitrary `--topk`, but rows always use `hit_at_10` and `precision_at_10`; `split_policy` is also hard-coded to `leave_genus`.

### Required fix

- Either remove configurability and enforce `topk == 10`, or dynamically emit `hit_at_{k}` / `precision_at_{k}`.
- Derive the reported split from the CLI instead of hard-coding it.
- Remove or implement unused `--keep-workdir`.

---

## 5. The “AMI” implementation is not AMI

**File:** `40_routing_umap_leiden_report.py`

`_ami()` computes max-normalized mutual information with expected MI fixed at zero. That is NMI-like, not adjusted mutual information.

The output columns and report call it `AMI(genus)` / `AMI(broad)`, which is incorrect.

### Required fix

Preferred:

- use `sklearn.metrics.adjusted_mutual_info_score`;
- retain shuffle null as additional context.

Fallback:

- rename every field and column to `NMI_maxnorm`;
- do not use “AMI-ish.”

## 6. The “Leiden” implementation is Louvain

`igraph.Graph.community_multilevel()` implements multilevel/Louvain clustering, not Leiden. Returning the method name `leiden_multilevel` is incorrect.

### Required fix

- Use `leidenalg.find_partition(...)` (or an igraph Leiden API if available), or
- label the fallback honestly as Louvain.

Do not name an artifact `UMAP/Leiden` if neither UMAP nor Leiden ran.

## 7. Clustering is performed in 2-D, unlike Junho’s design

Junho used CLR → UMAP-15D → Leiden, with 2-D visualization separate from clustering. The current script reduces to two dimensions and clusters the 2-D coordinates. This can erase high-dimensional neighborhood structure and is not a faithful advisor/Junho diagnostic.

### Required fix

- Generate UMAP-15D for clustering.
- Generate UMAP-2D separately for figures.
- Cluster the 15-D representation or its kNN graph.
- Record all UMAP / graph / resolution parameters.

## 8. The diagnostic does not implement its promised outputs

The preregistration asks for:

- AMI/NMI vs genus and broad;
- median cluster–Pfam best F1;
- shuffle null;
- silhouette;
- maps/figures.

Current code reports only NMI-like genus/broad values and writes embeddings. It does not calculate Pfam F1, silhouette, or generate figures.

### Required fix

Implement the promised diagnostics or narrow the preregistration before running:

- median best-Pfam F1 per cluster;
- silhouette in the clustering input space;
- shuffled-label/cluster null;
- BC3 and MoE 2-D figures colored by cluster, genus, broad, and selected Pfam;
- stratified sampling or full-data metrics so rare classes are not silently lost.

---

## 9. G2 PCA can leak held-out genome information

**File:** `39_probe_beyond_bc3.py`

`F7_pca20` is fitted once on the fixed G1 leave-genus atlas, then reused in leave-one-genome CV. For folds whose held-out genome contributed to that PCA fit, the representation is transductive: test covariates influenced the PCA axes.

No labels leak directly, but this is not a strict leave-one-genome feature pipeline.

### Required fix

Choose and document one defensible design:

1. **Fold-fit PCA:** inside each CV fold, fit PCA on training genomes only and transform the held-out genome; preferred.
2. **External fixed PCA:** fit on a truly external atlas disjoint from every probe genome.
3. Explicitly label the current design transductive and do not call it strict leave-one-genome CV.

## 10. Top-50 family selection uses all labels

Top families are selected globally before CV. That uses held-out labels to define the task.

### Required fix

- Predeclare a fixed family list from an independent atlas, or
- select top families inside each training fold and carefully define evaluation, or
- keep broad labels as the locked endpoint and make family exploratory.

## 11. Macro-F1 is nonstandard and inconsistent across folds

The custom `_macro_f1` averages over all classes retained in training, including classes absent from the test fold. Those absent classes receive F1=0. Different folds therefore average over different label inventories.

The paired representation comparison within a fold remains partially informative, but the reported macro-F1 is not standard and is difficult to compare across genomes.

### Required fix

- Use a fixed predeclared class set and standard macro-F1 semantics.
- Report per-class support and confusion matrices.
- Define behavior for classes absent in a fold before running.
- Add class-balanced logistic regression (`class_weight="balanced"`) as used in Junho’s probing, unless preregistered otherwise.

## 12. G2 lacks completeness and robustness gates

- A bootstrap over approximately 20 genome-fold F1 values is low-resolution.
- `g2_win` does not require a minimum number of completed folds.
- No fold-level prediction artifact is saved.
- Preregistered MCC / accuracy are not reported.
- NumPy OvR and sklearn multinomial logistic are materially different experiments.

### Required fix

- Require all expected folds or a predeclared minimum (with missing-fold diagnostics).
- Save per-query predictions and fold IDs.
- Report macro-F1, MCC, balanced accuracy/accuracy, per-class precision/recall.
- Use one locked backend on LRC; fallback backend should be smoke-test only, not mixed into scientific results.
- Consider bootstrap over held-out genomes as currently planned, but state n=20 and its limited precision.

---

## 13. Missing / underpowered results can be mislabeled as Fail

**Files:** `38_geometry_retrieval_summary.py`, `39_probe_beyond_bc3.py`, `41_geometry_residual_decision.py`

Examples:

- If G1 JSON is missing but G2 passes, decision ordering can emit “G1 Fail / G2 Pass.”
- If G1 JSON exists but the primary F7_pca20 broad rows are absent, `g1_broad_win=False` becomes a Fail.
- If G1 has n<500, it is treated as no win rather than low-power/incomplete.
- If G2 has zero or too few folds, `g2_win=False` can become a Fail.

### Required fix

Every sidecar should include:

- `complete`;
- `primary_comparison_present`;
- `n_scored` / `n_folds`;
- `powered`;
- `status` ∈ `{pass, fail, incomplete, underpowered, error}`.

`41_geometry_residual_decision.py` must check missing/incomplete states **before** Pass/Fail branches.

Add tests for:

1. G1 missing + G2 pass → incomplete, not G1 Fail;
2. G1 primary row missing → incomplete;
3. G1 n<500 → underpowered;
4. G2 zero/partial folds → incomplete/underpowered;
5. complete G1/G2 failures → Fail.

---

## Medium-priority issues

## 14. Early/late “layer” ablations remove only F2

`F7_drop_L0toL3` and `F7_drop_L8toL11` zero only the first 96 F2 dimensions. F5 transition/entropy features from those layers remain.

The preregistration states this accurately, but names can be misread as complete layer deletions.

### Required fix

Rename views to:

- `F7_drop_F2_L0toL3`;
- `F7_drop_F2_L8toL11`;

or implement true F2+F5 layer-wise ablations with clearly mapped F5 indices. Do not claim causal “layer removal” from the current views.

## 15. PCA model parameters are not saved

Only transformed matrices and summary provenance are written. The mean and components needed to transform future queries are discarded.

### Required fix

Save a model sidecar, e.g.:

`F7_pca20.model.npz` containing `mean`, `components`, EVR, feature order, fit row IDs/hash, and source feature provenance.

## 16. Ablation consistency is shape-checked, not content-checked

`37_build_ablated_views.py` loads F2/F5/F7 but only verifies dimensions. A stale or differently standardized F7 could pass.

### Required fix

On finite rows, validate that F7’s leading/trailing blocks correspond to the expected standardized F2/F5 construction or at least validate shared provenance hashes/commit and row alignment.

## 17. UMAP fallback can silently change the experiment

If UMAP/Leiden dependencies fail, the script falls back to PCA-2 + k-means while retaining the same output path and broad narrative.

### Required fix

- Fail fast for the preregistered diagnostic unless `--allow-fallback` is explicitly passed.
- Put the actual method in report title and filename.
- Do not compare fallback results directly to Junho’s UMAP-15D/Leiden analysis.

## 18. Submit job is monolithic

The 12-hour job performs PCA, two large retrieval runs, probe, UMAP, DIAMOND, then decision. A late DIAMOND/dependency failure prevents clean completion and makes reruns expensive.

### Recommendation

Split into dependency jobs:

1. build views;
2. G1 broad/family retrieval;
3. G2 probe;
4. RQ-D diagnostic;
5. G3 DIAMOND reference;
6. final decision after required sidecars validate.

At minimum, make each step idempotent and add a preflight that checks sklearn, UMAP, Leiden, DIAMOND, feature dimensions, and expected query counts.

---

## Metrics assessment

### Retrieval

The chosen metrics are appropriate:

- **hit@10:** locked “any usable neighbor” endpoint;
- **precision@10:** neighborhood density;
- **MRR:** how early the first correct neighbor appears;
- **paired bootstrap CI + sign test:** same-query comparison.

For single-label broad/family, a separate “recall@10” would duplicate hit@10. For multidomain labels, component recall remains appropriate.

### Residual probe

Macro-F1 is appropriate for imbalance, but only with a fixed, defensible label set and standard fold semantics. Add:

- per-class precision and recall;
- MCC;
- balanced accuracy;
- fold/genome support;
- paired fold-level and, where possible, per-query uncertainty.

### Traditional search

DIAMOND should report hit@10, precision@10, and MRR on the **same aligned queries**. It should be described as a sequence-search reference, not a ceiling.

---

## Required tests before LRC

Add tests for:

1. DIAMOND post-exclusion top-k over-fetching;
2. exact query-ID alignment across DIAMOND/F7/BC3;
3. atlas family support filtering (`min_family_atlas=5`);
4. dynamic `topk` field names or enforced topk=10;
5. true AMI or correctly named NMI;
6. Leiden vs Louvain method labeling;
7. fold-specific PCA excludes the held-out genome;
8. family list does not use held-out labels;
9. standard macro-F1 on absent classes;
10. decision incomplete/underpowered states;
11. PCA model save/load reproduces transformed rows.

Keep the current five tests; they are useful but insufficient.

---

## Recommended implementation order

1. Fix `41` state logic so missing/underpowered data cannot become Fail.
2. Fix `42` query/atlas alignment, over-fetching, metric names, and “ceiling” wording.
3. Make `39` fold-clean and standardize its metrics/backend.
4. Replace false AMI/Leiden labels and implement the promised `40` diagnostics.
5. Save PCA models and clarify ablation names.
6. Add focused tests.
7. Split/preflight the LRC workflow.
8. Run G1/G2/G3/RQ-D, then generate the decision memo.

## Final verdict

| Component | Readiness |
|-----------|-----------|
| PCA build (`36`) | **Nearly ready**; save PCA model |
| Ablations (`37`) | **Nearly ready**; clarify partial-layer naming/provenance |
| Retrieval summary (`38`) | **Good core**; add completeness status |
| Residual probe (`39`) | **Needs revision before science run** |
| UMAP/Leiden (`40`) | **Not methodologically accurate yet** |
| Decision (`41`) | **Needs missing/underpowered-state fixes** |
| DIAMOND (`42`) | **Needs aligned-pool and post-mask ranking fixes** |
| Submit job | **Runnable technically, but should not be used for final inference yet** |

The program remains worth doing. Fixing these issues will let it answer the advisor’s real question defensibly: whether MoE’s failure is largely a geometry/readout problem, whether it contributes residual information beside BC3, and where both methods sit relative to a traditional sequence-search baseline.
