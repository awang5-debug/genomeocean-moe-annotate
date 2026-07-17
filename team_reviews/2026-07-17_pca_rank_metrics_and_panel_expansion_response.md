# Response to PCA rank, metrics, and panel expansion review

**Date:** 2026-07-17
**Timing:** Before successful Phase 1C G1 result inspection

## Accepted and implemented

- PCA-20 remains the sole confirmatory dimension-matched G1 gate.
- PCA-50/96 remain supporting and PCA-200 is added as the one meaningfully
  larger exploratory rank; PCA-100 is not added.
- Current PCA retrieval is explicitly labeled as endpoint-atlas PC
  standardization (whitening-like).
- A variance-preserving PCA-20 cosine view is added using the identical saved
  PCA scores, so the comparison isolates post-PCA rescaling.
- F5→PCA20 and block-balanced F7→PCA20 are added as secondary/exploratory
  representations.
- One shared configuration defines view IDs, dimensions, rank, role, and
  retrieval preprocessing for builders, submission, validation, and reports.
- The G1 report now surfaces `very_hard`, post-mask attrition, nDCG@10,
  per-genome effects, genome-clustered uncertainty, macro-by-label effects,
  PCA EVR, and explicit global-MRR labeling.
- All G1 views and BC3 use one exact finite atlas/query pool per endpoint; its
  IDs and hash are propagated through G1 and G3.
- Family support determines query eligibility without deleting low-support
  labeled atlas distractors. PCA uses the exact frozen atlas-member manifest.
- The confirmatory sign test is exact binomial; precision@10 has a fixed
  denominator; undefined nDCG cases are excluded and counted.
- PCA diagnostics report the full atlas-only EVR spectrum and k80/k90/k95,
  GC/length/composition correlations, genome/genus/broad/family associations,
  and F2/F5/layer loading contributions.

## Partially accepted

- k80/k90/k95 are diagnostics, not additional retrieval treatments. A high
  threshold may retain most of F7 and does not automatically define a useful
  compact representation.
- nDCG@10 and macro-by-label metrics are secondary only. The metric family is
  intentionally limited to avoid post hoc endpoint proliferation.
- Strict pairwise hard-identity control for G2 is scientifically useful but is
  deferred to a separately preregistered sensitivity. The locked G2 claim
  remains cross-genome supervised residual value, not remote homology.

## Deferred

- Random projections, correlation pruning, sparse PCA, and autoencoders are not
  added to Phase 1C.
- The 100–200 genome external panel and its construction scripts are deferred
  until the representation and metrics are frozen.
- External sampling will not select taxa where BC3 performs poorly. Query genera
  will be absent from the reference atlas, while repeated atlas genera may be
  retained if a distinct leave-one-genome endpoint is planned.
