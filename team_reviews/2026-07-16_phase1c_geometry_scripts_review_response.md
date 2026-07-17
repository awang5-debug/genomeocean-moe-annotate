# Phase 1C geometry scripts — critical-review response

**Date:** 2026-07-16
**Parent:** `2026-07-16_phase1c_geometry_scripts_critical_review.md`

## Verdict

Accept the central conclusion: the initial scripts were not ready for scientific
LRC inference. No results had been inspected. The corrected methods were locked
in the preregistration before implementation.

## Accepted and implemented

- G3 uses the exact shared DIAMOND/F7/BC3 query intersection, family-support
  filtering, 1000-target over-fetching, post-mask diagnostics, and
  sequence-search **reference** wording.
- G2 uses strict leave-one-genome fold fitting from F2/F5 through scaling,
  F7 construction, PCA-20, and balanced multinomial logistic regression.
- Broad macro-F1 is the sole confirmatory G2 endpoint; automatic family switching
  was removed.
- G2 saves per-CDS predictions, fixed-class metrics, confusion matrices,
  secondary metrics, fold completeness, power, and explicit status.
- RQ-D uses true AMI, UMAP-15D for clustering, separate UMAP-2D for plotting,
  a symmetrized/deduplicated kNN graph, Leiden, median cluster-best-Pfam F1,
  shuffle nulls, and recorded parameters.
- G1/G2 decision sidecars carry explicit complete/powered/status fields;
  incomplete states bind before Pass/Fail.
- PCA models save means, components, EVR, feature order, fit CDS IDs, and fit-ID
  hashes.
- Partial F2-layer ablations were renamed to make their scope explicit and now
  validate F7 content against the atlas-standardized F2/F5 construction.
- The SLURM workflow has dependency preflight and independently rerunnable,
  idempotent stages.

## Qualified items

- Silhouette and expanded figure suites are optional; median Pfam F1 and its
  null are locked. One basic 2-D figure is emitted for interpretation.
- Paired DIAMOND CIs are descriptive support, not a G3 gate.
- Balanced class weighting is a pre-result locked design choice applied
  identically to all representations, not a claim that weighting is universally
  required by macro-F1.
- The legacy `42_diamond_family_ceiling.py` filename remains for compatibility;
  scientific text calls it a sequence-search reference.

## Denied

None of the high-priority correctness findings were denied.
