# Phase 1C LRC crash hotfix — Audit

**Date:** 2026-07-16
**Audience:** Coder and science lead
**Base commit:** `530b3cb` — `Optimize Phase 1C runtime safeguards`
**Scope:** Current uncommitted crash hotfix to `36_build_reduced_views.py`, `37_build_ablated_views.py`, preregistration, tests, and the end-to-end Phase 1C workflow
**Status:** Review before hotfix commit / LRC rerun

## Executive verdict

The crash diagnosis and core fix are **correct and scientifically defensible**:

- Historical `F7.npy` was constructed using **`split_random=atlas`** standardization.
- `37_build_ablated_views.py` incorrectly validated it as though it had been constructed using the leave-genus atlas; this contract mismatch caused the crash.
- The hotfix now validates historical F7 against its real random-atlas construction.
- `36_build_reduced_views.py` reconstructs F7 from F2/F5 using the **leave-genus atlas** before confirmatory PCA, preventing query covariates from influencing pre-PCA scaling.

The new synthetic `36 → 37 → 08 → 38` integration test passes. Current focused suite: **18 passed**.

However, the hotfix is currently **uncommitted and not yet safe for LRC rerun**. Cross-stage provenance and stale-artifact controls remain incomplete.

---

## 1. Crash diagnosis and fix

## Historical F7 contract

`phase0/p0a/07_compute_f7.py` explicitly builds:

```text
F7 = standardized concat(F2, F5)
scaler fit rows = eligible ∩ split_random=atlas
```

The original Phase 1C ablation validator instead recomputed expected F7 using `split_leave_genus=atlas`. Those two matrices need not match, so a correct historical F7 could fail validation.

## Corrected ablation behavior

`37_build_ablated_views.py` now:

1. loads F2/F5/F7;
2. identifies eligible `split_random=atlas` rows;
3. recomputes historical F7 using the same contract as `07_compute_f7.py`;
4. compares recomputed vs stored F7;
5. only then writes F2/F5 block ablations.

This is correct.

## Corrected PCA behavior

For confirmatory G1, `36_build_reduced_views.py` now:

1. loads raw F2 and F5;
2. rebuilds F7 with standardization fit on eligible `split_leave_genus=atlas`;
3. fits PCA on that same leave-genus atlas;
4. transforms all rows;
5. records the reconstruction in provenance.

This is preferable to applying PCA directly to historical random-atlas-scaled F7. PCA depends on feature covariance/scaling, so the pre-PCA reference set matters.

## Why ablations may still use historical F7

Retrieval standardizes each ablated feature matrix again on its evaluation atlas. For retained dimensions, the earlier feature-wise affine scaling is therefore largely canceled by the retrieval standardization. Constant-zero dropped dimensions remain dropped.

This is acceptable for the current **feature-block ablation**. The report must not call this causal expert ablation.

---

## 2. What is good in the current hotfix

1. The actual F7 construction contract was verified against `07_compute_f7.py`.
2. G1 PCA now uses a leakage-safe leave-genus scaling/PCA reference.
3. Provenance distinguishes reconstructed G1 F7 from stored historical F7.
4. Tests now include different random-atlas and leave-genus-atlas memberships.
5. A synthetic end-to-end G1 chain exercises:
   - reduced-view generation;
   - ablation generation;
   - retrieval for broad and family;
   - geometry summary and state gate.
6. Submit preflight now checks:
   - required metadata columns;
   - feature dimensions and finite counts;
   - 20 eligible genomes;
   - atlas IDs obey leave-genus atlas membership;
   - HMMER family labels exist;
   - sklearn PCA/logistic APIs;
   - UMAP/Leiden APIs;
   - requested stage names.
7. Default workflow remains conservative (`views,g1`).

---

## 3. Remaining blocker: stale artifacts can cross stage boundaries

Phase 1C stages are independently rerunnable, but dependent artifacts are not yet tied strongly enough to the current code/input contract.

Examples:

- G2 can accept an old `probe_beyond_bc3_benchmark.json`.
- G3 can accept an old `geometry_g1_family_per_query.tsv`.
- RQ-D can load stale PCA matrices.
- The decision stage can combine G1/G2/G3/RQ-D sidecars from different commits or datasets.
- Running `g1` without `views` can consume old derived feature matrices.

This can produce a technically successful but scientifically incoherent decision memo.

## Required fix

Create or enforce a Phase 1C run manifest containing at least:

- git commit;
- dirty/clean worktree status;
- metadata row count / hash;
- atlas-members hash;
- family-label hash;
- F2/F5/F7 shapes and hashes or stable provenance IDs;
- split policy / identity;
- generated UTC.

Each stage sidecar should reference the same manifest ID.

Before consuming an artifact, require:

1. artifact `code_commit == current HEAD`;
2. manifest/input IDs match;
3. expected split, identity, label field, and feature view match;
4. artifact status is complete/appropriate.

## Specific G2 benchmark issue

The benchmark artifact currently records timing/convergence but not enough identity information.

Add:

- `code_commit`;
- sklearn version;
- metadata/input manifest ID;
- feature shapes / input hashes;
- benchmark genome;
- n_train / n_test;
- total fold runtime.

The full G2 stage should reject a stale benchmark.

## Specific decision issue

`41_geometry_residual_decision.py` correctly handles missing/underpowered statuses, but it does not validate that G1/G2 sidecars come from the same commit/input manifest.

Add a compatibility check. Incompatible sidecars must produce **incomplete**, not Pass or Fail.

---

## 4. Derived-view provenance checks are still too weak

`check_geometry_views` currently checks shapes and one `F7_pca20` source string.

## Required checks

For every required derived view:

- matrix exists;
- row count/dimension matches;
- provenance exists;
- provenance commit/manifest matches current run;
- source feature definition matches;
- fit split is correct;
- PCA fit-CDS hash matches the canonical leave-genus atlas set;
- ablation block ID matches the requested view.

Do not accept a PCA matrix solely because its filename and shape match.

---

## 5. Scientific preflight needs counts, not only columns

Current preflight verifies metadata columns and family-label availability, but should also validate the scientific population before expensive jobs.

## Required report / gates

Log and require:

- total metadata rows;
- duplicate CDS IDs = 0;
- eligible rows;
- evaluable broad-label rows;
- broad rows by `atlas` / `calibration` / `query`;
- family-label rows by split;
- leave-genus atlas and query counts;
- atlas/query overlap = 0;
- number of genomes and genera by split;
- broad-label class counts;
- family atlas-support filter counts;
- primary broad query n≥500;
- family query count sufficient for supporting analysis.

This is important because Dori and LRC have historically differed in whether patched broad labels/results were present.

Fail during preflight, not after PCA/retrieval, if labels or splits are empty.

---

## 6. Preregistration amendment must be explicit

The original preregistration was locked on 2026-07-15. The crash revealed a preprocessing-contract ambiguity.

The fix is defensible because the prior run crashed before successful G1 results were inspected. However, do not silently replace the lock text.

Add a dated section:

> **Implementation clarification — 2026-07-16, before successful G1 result inspection:** Historical `F7.npy` uses random-atlas scaling. Confirmatory G1 PCA reconstructs F7 from F2/F5 using leave-genus-atlas scaling, then fits PCA on that same atlas. This corrects an artifact/split contract mismatch and does not change the locked endpoint or win rule.

Record the hotfix commit after it is created.

---

## 7. Dependency/API and runtime assessment

## Good

- sklearn PCA/logistic constructor smoke exists.
- UMAP/Leiden constructor/API smoke exists.
- DIAMOND version is checked.
- Unknown/empty stage names fail.
- G2 requires a one-fold benchmark.
- 48 GB is adequate for the present matrices.

## Remaining runtime gate

The G2 benchmark is checked for convergence, but not for projected full runtime.

Before full G2:

```text
projected G2 time ≈ one-fold total time × number of folds
```

Require that this fits the requested wall time with a safety buffer (e.g. ≤70–80% of allocation), or increase resources/time.

Record:

- PCA time;
- each classifier fit/predict time;
- total fold time;
- projected full runtime.

## Thread control

Consider setting thread environment variables to the allocated CPU count:

```bash
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-8}"
```

This prevents accidental oversubscription and makes benchmark extrapolation more reliable.

---

## 8. Synthetic test coverage

## Good

The new test exercises the complete G1 contract:

```text
36 reduced views
→ 37 ablations
→ 08 broad/family retrieval
→ 38 paired summary/state
```

This directly covers the crash class.

## Still needed

1. **G2 main fixture**
   - multiple synthetic genomes;
   - fold-specific randomized PCA;
   - all three classifiers;
   - benchmark-only artifact;
   - confirmatory sidecar;
   - stale benchmark rejection;
   - non-convergence → incomplete.

2. **G3 end-to-end fixture**
   - fake/mock DIAMOND executable;
   - deterministic bitscore output;
   - family-support filtering;
   - hard exclusions;
   - exact shared query set;
   - post-mask shortfall status.

3. **Decision compatibility fixture**
   - mixed commits/manifests → incomplete;
   - matching complete sidecars → proper decision.

4. **RQ-D dependency integration**
   - small LRC API smoke through UMAP-15D, graph, Leiden, AMI, and Pfam F1.

Unit tests of helpers alone are not sufficient for external-tool and stage-contract failures.

---

## 9. Additional restartability / failure-path defects

An independent read-only review confirmed the stale-artifact concerns above and identified additional crash-path issues.

## G2 has no fold checkpoint/resume

The full G2 probe executes all ~20 leave-one-genome folds in one process and writes the scientific outputs only after all folds complete. A late timeout or node failure discards completed work.

### Required fix

Implement one of:

1. `--fold-genome <id>` producing one deterministic fold artifact, followed by a separate aggregation script; preferred for SLURM arrays, or
2. per-fold atomic checkpoints plus `--resume` with strict manifest/commit validation.

The aggregator must:

- require every expected genome fold;
- reject duplicate folds;
- require identical code/input/preprocessing manifests;
- preserve paired BC3/F7/concat predictions;
- emit incomplete rather than Fail when folds are absent.

Avoid repeatedly materializing `f2[idx]` and `f5[idx]` inside every fold when a single aligned eligible matrix can be prepared once.

## G2 empty-fold reporting can crash

If no folds complete, method summary values are `None`, but report construction formats them using `:.4f`. This raises a second exception instead of writing an `incomplete` sidecar.

### Required fix

- Format missing metrics as `—` / `null`.
- Atomically write an explicit `status=incomplete` sidecar before returning.
- Add tests for zero completed folds, partial methods in one fold, and non-convergence in every fold.

## Outputs should be atomic

A failed rerun can leave an older report/JSON in place. Later stages may read it as current.

### Required fix

Write every report/sidecar to a temporary run-specific path and atomically rename/promote it only after successful validation. On stage start, do not overwrite the last valid result until the new one is complete; on decision synthesis, require the current run manifest.

## G3 shortfall status is internally inconsistent

`42_diamond_family_ceiling.py` can emit:

```text
status = complete_with_postmask_shortfall
complete = True
```

If DIAMOND truncation leaves fewer than ten post-mask candidates, hit@10/precision@10 are not fully comparable to the other methods.

### Required fix

- Set `complete=False` (or a distinct `comparable=False`) when post-mask shortfalls occur.
- Do not use G3 comparative wording until the shortfall count is zero or a sensitivity run demonstrates stability.
- Preserve the descriptive rows, but label the comparison incomplete/biased.

## Stage selection is not fully independent

The submit preflight currently requires FAA, HMMER labels, atlas, vectors, and base feature matrices even for a `decision`-only stage. This conflicts with the independently rerunnable-stage design.

### Recommended fix

Validate only the dependencies required by requested stages, while always validating shared run-manifest compatibility.

## G1 `very_hard` prereg output is missing

The preregistration says primary `hard` and “also log `very_hard`,” but the current submit stage runs only `hard`.

### Required decision

- Add a separate supporting `very_hard` retrieval run and label it non-primary, or
- add a dated prereg clarification that Phase 1C runs hard only.

Do not silently claim the preregistration was fully executed when `very_hard` is absent.

---

## 10. Scientific defensibility

## G1

The corrected G1 directly tests the advisor’s dimensionality/geometry concern:

- same leave-genus atlas reference;
- PCA fit without query influence;
- paired hit@10 / precision@10 / MRR vs BC3;
- hard identity exclusion;
- locked PCA-20 primary.

This remains defensible.

## Ablations

These are feature-block sensitivity analyses:

- F2 only;
- F5 only;
- selected F2 layer blocks removed.

They do not causally disable experts. Use “feature ablation,” not “expert causality.”

## G2

G2 tests supervised residual value beyond BC3, not retrieval rescue. A Pass supports **development** of a supervised sidecar only.

## RQ-D

UMAP/Leiden remains diagnostic and cannot override G1/G2.

## G3

DIAMOND remains a sequence-search reference, not a ceiling or MoE gate.

---

## 11. Safe LRC rerun sequence

Do not run the current uncommitted hotfix.

### Step 1 — finish / verify on Dori

1. Implement provenance/manifest checks.
2. Add scientific count preflight.
3. Add dated prereg clarification.
4. Run focused + unaffected tests.
5. Commit hotfix.
6. Verify clean code worktree (ignored result directories are acceptable).
7. Push.

### Step 2 — synchronize LRC

On LRC:

1. pull the exact hotfix commit;
2. print and record `git rev-parse HEAD`;
3. confirm worktree code is clean;
4. archive stale Phase 1C derived artifacts/reports from the crashed run.

Prefer archiving to silent reuse.

### Step 3 — regenerate G1 from source artifacts

Run:

```bash
PHASE1C_STAGES=views,g1 sbatch submit/p0a/run_geometry_residual_phase1c.sh
```

Do not run `g1` alone for the first hotfix rerun.

### Step 4 — inspect before continuing

Check:

- preflight counts;
- PCA provenance / fit-CDS hash;
- G1 per-query row counts;
- G1 status and paired metrics;
- log completion and peak memory/time.

Then run G2 smoke, not full G2:

```bash
PHASE1C_STAGES=g2-smoke sbatch submit/p0a/run_geometry_residual_phase1c.sh
```

Proceed only after timing and convergence review.

---

## Final verdict

| Area | Status |
|------|--------|
| Crash root cause | **Correctly identified** |
| F7 historical contract fix | **Correct** |
| Leakage-safe G1 PCA reconstruction | **Correct** |
| Synthetic G1 integration | **Good; passes** |
| Dependency/API preflight | **Improved** |
| Scientific count/split preflight | **Needs completion** |
| Cross-stage artifact provenance | **Blocking gap** |
| G2 fold checkpoint/resume | **Blocking gap before full G2** |
| Failure-path atomic outputs | **Blocking gap** |
| Prereg documentation | **Needs dated clarification** |
| Current LRC readiness | **Not yet — hotfix uncommitted and stale-artifact controls incomplete** |

The hotfix preserves the scientific question and fixes a real implementation mismatch without outcome-driven tuning. Once provenance compatibility, scientific counts, and the prereg amendment are added and committed, the safe next action is a fresh `views,g1` run on LRC.
