# Phase 1C preregistration — Geometry, residual value, traditional reference

**Date:** 2026-07-15
**Branch:** `retrieval-based-pipeline-awang`
**Parent design:** `team_reviews/2026-07-15_geometry_residual_advisor_methods_plan.md`
**Coder response:** `team_reviews/2026-07-15_geometry_residual_plan_response.md`
**Science tip:** _initials / date before treating LRC numbers as confirmatory_

---

## Implementation clarification — 2026-07-16, before successful G1 inspection

The first LRC `views` run failed before retrieval results were produced because
historical `F7.npy` uses eligible `split_random=atlas` scaling, while its new
validator incorrectly assumed leave-genus-atlas scaling. Historical F7 is now
validated against its actual construction contract. Confirmatory G1 PCA
reconstructs F7 from raw F2/F5 using eligible `split_leave_genus=atlas`
standardization and then fits PCA on that same atlas. This corrects an
artifact/split contract mismatch; it does not change the locked endpoint,
primary `hard` setting, PCA-20 view, or win rule. `very_hard` is logged only as
a supporting sensitivity analysis.

The implementation clarification was committed as `b540951`. Every generated
provenance sidecar also records the exact executing commit.

---

## Methods addendum — 2026-07-17, before successful G1 inspection

The confirmatory endpoint remains `F7_pca20` versus BC3_aa under
`leave_genus · hard · broad hit@10`, with the same win rule. The following are
predeclared secondary analyses and cannot replace that gate:

- nested F7 PCA ranks 50, 96, and exploratory 200;
- the same PCA-20 scores with variance-preserving cosine retrieval;
- F2→PCA20, F5→PCA20, and block-balanced F7→PCA20;
- `very_hard` retrieval;
- nDCG@10, macro-by-label summaries, per-genome effects, and genome-clustered
  bootstrap uncertainty;
- PCA EVR, loading, GC/length/composition, taxonomy, and label-association
  diagnostics.

The locked primary applies endpoint-atlas coordinate standardization to retained
PC scores before L2/cosine retrieval. This is whitening-like PC rescaling, not
merely top-k variance retention. The variance-preserving PCA-20 secondary keeps
the saved PCA score variances and applies only L2 normalization. Because broad
and family endpoints have different evaluable atlas subsets, their
post-PCA standardization parameters can differ; comparisons are made only
within endpoint.

Within each endpoint, every G1 view and BC3_aa uses the exact same finite
atlas/query CDS pool. The pool IDs and hash are saved. Family support (≥5 atlas
members) is computed after this intersection, and only queries with a supported
atlas family are scored. All labeled atlas families remain candidate
distractors; low-support families are not removed from the neighbor database.
PCA fitting starts from the exact frozen atlas-member manifest and records its
hash; non-finite rows are excluded identically by the saved fit-row hash.

PCA-200 is the only added rank; PCA-100 is not run because it is effectively
duplicative of PCA-96. k80/k90/k95 are reported from the atlas-only full EVR
spectrum but are not promoted to retrieval views. No reducer or rank is selected
after observing query outcomes. External-panel expansion is deferred until
Phase 1C methods are frozen.

---

## Overarching goal

Decide whether frozen GenomeOcean MoE routing should **replace**, **sidecar**, or **cede** BC3_aa for functional CDS annotation under `leave_genus` · `hard` on the locked 20-genome panel. Phase 0–1 answered **replace = No**. Phase 1C tests geometry rescue, residual/advisor value, and placement against a DIAMOND sequence-search reference.

---

## Claims

### G1 — Geometry / dim (primary confirmatory)

After pre-registered PCA (`F7_pca20`) and/or pre-registered block ablations, MoE either beats BC3_aa on locked retrieval or still fails.

**Null:** For locked view `F7_pca20`, paired mean Δ(hit@10) vs BC3_aa has CI_lo ≤ 0 or sign p ≥ 0.05 on leave_genus · hard · **broad**.

**Supporting:** same view · **family** hit@10 (not alone confirmatory).

### G2 — Residual beyond BC3

concat(BC3_aa ∥ F7_pca20) improves multi-class label prediction over BC3-only.

**Null:** Δ macro-F1 (concat − BC3) ≤ 0 under leave-one-genome CV with bootstrap CI_lo ≤ 0.

**Primary label:** `broad` only. There is no automatic endpoint switching.

**Locked probe:** strict leave-one-genome preprocessing from aligned pre-F7 F2/F5.
Within each fold: fit F2 and F5 standardization on training genomes; concatenate
to F7; fit PCA-20 on training genomes; transform the held-out genome; then fit
class-weight-balanced multinomial logistic regression. Use the same model and
hyperparameters for BC3_aa, F7_pca20, and concat. The scientific backend is
scikit-learn; any NumPy fallback is smoke-test-only and cannot produce a G2 result.
PCA uses scikit-learn randomized SVD with `n_components=20`,
`random_state=7`, `iterated_power=4`, and `n_oversamples=10`. Before the full
probe, run one timing fold; the benchmark is operational only and cannot produce
a G2 result. Every classifier fit must converge; any convergence warning or
max-iteration hit makes G2 incomplete rather than Fail.

Top-50 HMMER-family probing is exploratory only and must use a family list fixed
from an independent atlas (or training-fold-only selection with explicitly
non-comparable fold tasks). It cannot replace the broad endpoint.

### G3 — Traditional placement (DIAMOND reference)

On the same eligible query set and HMMER family labels, DIAMOND blastp top-10 family hit@10 is reported alongside F7 and BC3_aa (not a MoE win condition).

**Null / use:** Descriptive placement. MoE or BC3 may lag the sequence-search
reference; that informs product reframing, not a Pass for MoE. “Ceiling” is retained
only in legacy filenames, not as a scientific claim.

### Non-claims

- UMAP/Leiden aesthetics ≠ annotator Pass.
- Post-hoc best PCA rank / best ablation ≠ confirmatory.
- Phase 1 full-pool replace claim (already Fail).

---

## Dataset / controls

| Item | Spec |
|------|------|
| Panel | Same 20 genomes; existing F2/F5/F7/BC3_aa |
| Split | Primary `leave_genus`; G2 probe CV = strict leave-one-genome |
| Identity | Primary `hard` (`cluster_70`); also log `very_hard` |
| Labels | broad YAML; family = `family_labels_hmmer.tsv` |
| PCA fit | G1: rebuild F7 from F2/F5 with scaling and PCA fit on **leave_genus atlas rows only**. G2: training genomes only inside every fold |
| Protocol | Existing/full views use atlas standardization + cosine. PCA primary uses endpoint-atlas PC standardization + cosine; `F7_pca20_varpres` preserves PCA score variance before cosine |

---

## Metrics

**Retrieval (G1):** hit@10 (primary), precision@10, global first-hit MRR,
nDCG@10; paired Δ + CDS bootstrap 95% CI on mean Δ + sign test.
Precision@10 uses a fixed denominator of 10; unavailable post-mask slots count
as zero. nDCG is undefined and excluded from its aggregate when no relevant
post-mask atlas item exists, with that count reported. The confirmatory sign
test is the exact two-sided binomial test over discordant pairs (ties excluded).
Win: Δ>0 and CI_lo>0 and p(sign)<0.05; n_scored ≥ 500.
Secondary robustness reports per-genome mean Δ, equal-genome bootstrap CI,
genome wins/losses, macro-by-label performance with minimum 20 queries/label,
and pre-mask/zero-positive/zero-neighbor/1–9/≥10 post-mask counts for both
methods. Macro-label values are descriptive, use one frozen common label
universe, and report focus/control hit@10 and precision@10. These do not alter
the gate.

**Probe (G2):** fixed-class macro-F1 primary; accuracy, balanced accuracy, and
MCC secondary. Save per-CDS out-of-fold predictions and fold IDs. Bootstrap paired
macro-F1 differences over held-out genomes (approximately 20 folds; limited
precision). Win: complete/powered run and Δ macro-F1 concat−BC3 with CI_lo>0.

**DIAMOND (G3):** family hit@10 / precision@10 / MRR on the exact shared
DIAMOND/F7/BC3 query intersection (descriptive). Save the shared query IDs and
post-hard-mask neighbor counts.

**Clustering (diagnostic):** true AMI(genus), true AMI(broad), median
cluster–Pfam best F1 + shuffle null. Use the same sampled CDS IDs for BC3 and MoE,
UMAP-15D for clustering, and a separate UMAP-2D projection for visualization.
Leiden graph parameters, resolution, and seed are recorded. At least one basic
2-D map is emitted. Banner: not Pass. Silhouette and additional figures are optional.

Locked RQ-D defaults: family-labeled, broad-evaluable CDS only; broad-stratified
sample of at most 8,000; `n_neighbors=30`; `min_dist=0.1`; Leiden
`resolution=1.0`; `seed=7`. These metrics do not describe all ~70k CDS and do
not include non-coding RNA classes.

**Do not** report single-label “recall@10” as separate from hit@10.

---

## Confirmatory order (multiplicity)

1. G1: `F7_pca20` vs BC3 · leave_genus · hard · broad hit@10
2. G1 supporting: same · family
3. G2: concat vs BC3 macro-F1 (broad)
4. Ablation ranking + UMAP = supporting / diagnostic
5. PCA 50/96 supporting; PCA-200, F5-PCA20, block-balanced PCA20, and
   variance-preserving PCA20 exploratory
6. G3 DIAMOND sequence-search reference table (parallel OK)

---

## Ablation blocks (locked)

| Block ID | Definition |
|----------|------------|
| `F7_no_F5` | F2-only (96-d) |
| `F7_no_F2` | F5-only (716-d) |
| `F7_drop_F2_L0toL3` | Zero F2 dims for layers 0–3 (indices 0:32); keep F5 |
| `F7_drop_F2_L8toL11` | Zero F2 dims for layers 8–11 (indices 64:96); keep F5 |

Noise-per-layer: exploratory CLI only.

---

## Decision rules

| Outcome | Implication |
|---------|-------------|
| G1 Pass | Unexpected geometry rescue — still do not auto-scale P0-B; science lead review |
| G1 Fail | Geometry did not rescue kNN (expected) |
| G2 Pass only | Supports development of a **supervised MoE sidecar**; does not establish a retrieval sidecar |
| G2 Fail | Prefer product reframing (path A) or new representation arm |
| G3 | Place F7/BC3 beside the DIAMOND sequence-search reference |

---

## Artifacts

- `phase0/features/F7_pca{20,50,96,200}.npy`,
  `F7_pca20_varpres.npy`, `F2_pca20.npy`, `F5_pca20.npy`, and
  `F7_blockbalanced_pca20.npy` + provenance
- `phase0/features/F7_{no_F5,no_F2,drop_F2_L0toL3,drop_F2_L8toL11}.npy`
- `phase0/reports/geometry_retrieval_summary.md`
- `phase0/reports/probe_beyond_bc3.md`
- `phase0/reports/geometry_umap_leiden.md`
- `phase0/reports/pca_confounder_diagnostics.md`
- `phase0/reports/diamond_family_ceiling.md`
- `phase0/reports/geometry_residual_decision.md`
