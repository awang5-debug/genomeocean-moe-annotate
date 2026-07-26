# Geometry / residual / sequence-reference decision (Phase 1C)

**Generated:** 2026-07-17T20:51:58Z
**code_commit:** `9a1eecc1435cd0daa954dda0b23b5dada3eec92e`

## Overarching goal

Decide whether frozen GenomeOcean MoE routing should replace, sidecar, or cede BC3_aa under leave_genus · hard. Phase 0–1 already answered **replace = No**; missing Phase 1C outputs cannot reverse or soften that result.

| claim | status | notes |
|-------|--------|-------|
| G1 geometry | **fail** | primary=F7_pca20 n=5063 |
| G2 residual | **fail** | Δ=0.0048736246631630575 CI=[-0.0003028484037757573, 0.010523554649532562] |
| G3 DIAMOND reference | **incomplete_postmask_shortfall** | shared n=7597 |
| RQ-D diagnostic | **diagnostic_complete** | not a Pass metric |
| RQ-D PCA/confounder diagnostic | **diagnostic_complete** | not a Pass metric |

## Overall status: **fail**

G1 Fail / G2 Fail: geometry did not rescue kNN and the preregistered linear PCA-20 sidecar probe did not establish residual lift; prefer product reframing or a new representation arm.

### Binding constraints

- Missing, partial, or underpowered stages are never converted to Fail.
- RQ-D cannot override G1/G2.
- G3 is a sequence-search reference, not a ceiling or MoE gate.
- This memo alone does not authorize P0-B.

