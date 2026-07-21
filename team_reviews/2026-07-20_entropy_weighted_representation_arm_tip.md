# Entropy-weighted MoE representation arm (Workstream B) — gated tip

**Date:** 2026-07-20  
**Status:** **implementation scaffolded; execution gated on Workstream A**  
**Parent:** `team_reviews/2026-07-20_gap_niche_quantification_prereg.md`  
**Code:** `phase0/lib/moe_feature_views.py` pooling mode `entropy_weighted` → view `F7_entropy_weighted`

## Gate (do not skip)

Pursue GPU re-extract **only if** `phase0/reports/gap_niche_enrichment.json` has:

```json
"decision": { "pursue_entropy_weighted_arm": true, ... }
```

typically via hypothesis `H_entropy_sharp_rescue` (among DIAMOND-gap genes where composition also fails, MoE rescues enrich at lower routing entropy than remaining double-failures / Neither, with ≥2-genome replication). Secondary Comp-only specificity (`H_entropy_vs_comp_only`) may be reported but **must not** alone set `pursue_entropy_weighted_arm`.

If the enrichment report says `pursue_entropy_weighted_arm: false` or `data_unavailable`, **do not** launch extract jobs for this arm.

## Definition

Per layer, for token router probabilities \(p_t\):

\[
H_t = -\sum_i p_{t,i}\log p_{t,i},\qquad
w_t \propto e^{-H_t},\qquad
\sum_t w_t = 1
\]

F1 block for that layer = \(\sum_t w_t p_t\). Concatenate 12 layers → 96-D F1; CLR → F2; concat standardized F5 → **`F7_entropy_weighted`**.

Requires **per-token** router probs at extract time (cannot rebuild from merged mean-pooled `F7.npy`).

## Evaluation rules (if gate opens)

1. Leave-genus · hard · broad hit@10 vs `BC3_aa` (same win rule as G1).
2. Optional residual/concat probe vs composition (same honesty as G2).
3. Do **not** substitute this view into the failed confirmation gap gate without a **new** tip that locks the view name before sealed re-run.
4. Report as a **new representation arm**, not a rescue of frozen `F7_pca20`.

## Operational steps (after gate)

1. Re-run GPU routing extract with pooling including `entropy_weighted` (NPZ key `f1_entropy_weighted`).
2. Align / merge → `F1_entropy_weighted.npy` → `07_compute_pooling_f7.py --pooling entropy_weighted`.
3. Retrieval + paired CI vs BC3; write coder summary before any product wording.

## Claim boundary

Scaffolding this pooling mode in-repo is **not** authorization to run LRC jobs or claim MoE improvement.
