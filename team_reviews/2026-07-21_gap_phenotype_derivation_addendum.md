# Gap phenotype derivation — prereg addendum (Q4 / C4)

**Date:** 2026-07-21  
**Parent:** `team_reviews/2026-07-20_gap_niche_quantification_prereg.md`  
**Reviewer blocker:** B3 in `2026-07-21_moe_niche_next_phase_critical_review.md`

## Problem

Gap MoE/BC3 prediction TSVs (`61_gap_neighbors_to_predictions.py`) mark `is_gap=1` but do **not** carry `gap_phenotype`. Without a locked join, Q4 enrichment collapses to `unknown` and Tier 1 C4 is empty.

## Locked derivation (do not invent levels after seeing winners)

Join confirmation DIAMOND per-query:

`phase0/diamond_phase2/confirm/diamond_per_query.tsv`

onto gap query IDs. Assign **exactly one** phenotype with this **first-match priority**:

| Priority | Phenotype | Rule |
|----------|-----------|------|
| 1 | `no_raw_alignment` | `n_raw_hits ≤ 0` and `n_postmask_neighbors ≤ 0` |
| 2 | `postmask_shortfall` | `n_postmask_neighbors < topk` (default topk=10) |
| 3 | `low_bitscore` | `top_bitscore` (else `bitscore`) `< min_bitscore` (default 50) |
| 4 | `low_qcov` | `query_cover` (else `qcov`) `< min_cover` (default 0.5) |
| 5 | `abstain` | DIAMOND `abstain` flag true after the above do not match |
| 6 | `unknown_fail_closed` | otherwise (including missing fields) |

Defaults match `phase0/lib/phase2_annotator_config.py` (`TOPK`, `DEFAULT_MIN_BITSCORE`, `DEFAULT_MIN_QUERY_COVER`).

## Implementation

`phase0/p0a/56_gap_niche_enrichment.py`:

- `--diamond-per-query` (default confirm path)
- `derive_gap_phenotype()` + join into gene table before Q4
- Report `q4_phenotype_join` counts in JSON

## Out of scope

- Post-hoc phenotype labels after enrichment winners are known  
- Collapsing or renaming levels after LRC A without a new tip  
