# Gap niche hypotheses (Workstream A deliverable)

**Date:** 2026-07-21 (amended after results critical review)  
**Prereg:** [`2026-07-20_gap_niche_quantification_prereg.md`](2026-07-20_gap_niche_quantification_prereg.md)  
**Results summary:** [`2026-07-21_gap_niche_enrichment_results_for_reviewer.md`](2026-07-21_gap_niche_enrichment_results_for_reviewer.md)  
**Reviewer critique:** [`2026-07-21_gap_niche_enrichment_results_critical_review.md`](2026-07-21_gap_niche_enrichment_results_critical_review.md)  
**Coder reply:** [`2026-07-21_coder_reply_length_provisional_tier1_d2.md`](2026-07-21_coder_reply_length_provisional_tier1_d2.md)

## Sealed A decision (corrected gate)

| Field | Value |
|-------|-------|
| Status | `niche_hypotheses` (provisional) |
| Pooled MoE rescue rate | 0.146 (1545 / 10547) |
| Q1 entropy MoE-only − Neither | **+0.005** (higher; sharp-routing falsified) |
| **`pursue_entropy_weighted_arm`** | **`false`** |

### Primary hypothesis (provisional — effect size + confounders required)

1. **H_length_rescue** [moe_only_vs_neither] — MoE rescues may enrich among longer proteins vs Neither. **Not defensible as a defined niche until** genome-mean Δ(aa_length)+CI+stratum means and Q2/Q4/GC / within-stratum length checks are reported (Tier 1 job).

### Rejected

- **H_entropy_sharp_rescue** — falsified (wrong sign).

### Footnote only (not a co-equal niche)

- Entropy vs Comp-only secondary contrast — numbers only in enrichment JSON/`secondary_notes`; does not open Workstream B.

## Next

`sbatch submit/p0a/run_gap_niche_tier1_d2.sh` → sync `team_reviews/artifacts/` → review length magnitude, confounders, C2 harm, D2 oracle. **No** entropy GPU / D1 / product Pass.
