# Phase 1C hardened commit follow-up — response

**Date:** 2026-07-16
**Parent:** `2026-07-16_phase1c_hardened_commit_review.md`

## Verdict

Accept the remaining runtime and robustness recommendations. The scientific
questions remain unchanged; these changes make their execution and interpretation
safer before LRC.

## Implemented

- G1 F7 PCA now performs one exact maximum-rank fit and derives lower locked
  ranks by component slicing.
- G2 now locks sklearn randomized PCA-20 (`random_state=7`,
  `iterated_power=4`, `n_oversamples=10`) for every fold.
- A separate `g2-smoke` workflow stage times one complete fold before the full
  G2 job; the full stage requires its successful benchmark artifact.
- Every logistic fit captures convergence warnings and iteration counts.
  Non-convergence or a fit error makes G2 incomplete rather than Fail.
- G2 reports are explicit that a Pass supports **development of a supervised
  MoE sidecar** and does not establish a retrieval sidecar.
- RQ-D parameters and the family-labeled, broad-evaluable CDS subset are locked
  and stated explicitly.
- DIAMOND hits are deduplicated by target and explicitly sorted by descending
  bitscore before hard masking and top-10 scoring.

## Qualified items

- Exact SVD remains locked for G1, where one atlas fit supplies all tested ranks.
  Randomized PCA is limited to the repeated G2 fold pipeline and is fixed before
  results.
- Leiden resolution 1.0 remains the locked diagnostic default. It is not tuned
  against labels and is not intended to reproduce Junho's cluster count.

## Denied

None of the requested robustness changes.
