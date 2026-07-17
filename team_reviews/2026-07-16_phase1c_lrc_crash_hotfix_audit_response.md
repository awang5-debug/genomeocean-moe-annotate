# Response to Phase 1C LRC crash hotfix audit

**Date:** 2026-07-16

## Verdict

The crash diagnosis was accepted. All concrete correctness and restart-safety
findings relevant to the staged Phase 1C workflow were also accepted.

## Implemented before rerun

- Historical `F7.npy` is validated against its actual eligible
  `split_random=atlas` construction.
- Confirmatory G1 PCA reconstructs F7 from F2/F5 with leave-genus-atlas
  scaling and records both scaler parameters and source hashes.
- Every required derived view is checked for shape, current commit, metadata
  hash, source-feature hashes, fit policy, and canonical fit-CDS hash before
  G1 or RQ-D consumes it.
- Preflight is stage-specific and reports/gates split populations, duplicate
  IDs, broad-label counts, family support, atlas membership, and the locked
  20-genome panel.
- G1 now logs `very_hard` as supporting while retaining `hard` as primary.
- G2 benchmark artifacts bind to code, metadata, F2, F5, vectors, and sklearn
  version; projected runtime is gated with a safety margin.
- G2 writes atomic per-genome checkpoints and resumes only
  manifest-compatible completed folds.
- G3 requires a compatible current G1 sidecar/per-query commit, reports
  MRR@10 consistently, and marks post-mask shortfall as incomplete.
- Decision synthesis rejects mismatched code revisions or metadata panels.
- Stage outputs are removed before rerun so a failed attempt cannot leave an
  older result available to downstream stages.
- A dated preregistration clarification records that the preprocessing fix
  occurred before successful G1 result inspection.

## Partially accepted

A single central run manifest was not added. Instead, consumers enforce
artifact-specific compatibility using current git commit, metadata hash,
source-feature hashes, fit-row hashes, configuration fields, and (for G2) a
deterministic input-manifest ID. This is stricter at each actual dependency
boundary while preserving independently rerunnable stages.

Atomic promotion was implemented for G2 fold checkpoints. For top-level stage
reports, the SLURM driver removes prior outputs before starting each stage;
therefore interruption yields a missing/incomplete stage rather than silently
reusing an older report.

## External prerequisite

The default cluster Python currently has an incompatible NumPy/pandas/sklearn
installation. This is not bypassed. G2 and RQ-D perform dependency/API
preflight and stop before scientific work unless `PYTHON` points to a
compatible environment.
