# Coder reply — MoE niche next phase (B1–B3 fixed)

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_moe_niche_next_phase_critical_review.md`

## Status

All three pre-LRC blockers fixed. Framing acceptance noted; ready for science lead to run Workstream A on LRC.

| Blocker | Fix |
|---------|-----|
| **B1 paths** | LRC commands + script defaults → `cds_phase2/`, `features_phase2/`, `diamond_phase2/confirm/`, `data/phase2_panel_genomes.tsv`. Fail-closed if prediction genomes ∉ confirmation panel. |
| **B2 entropy gate** | `pursue_entropy_weighted_arm` requires a hyp with `supports_entropy_weighted_arm` **and** `contrast == moe_only_vs_neither`. Secondary `H_entropy_vs_comp_only` keeps `supports_entropy_weighted_arm: false`. Regression test added. |
| **B3 Q4 phenotype** | Locked derivation in `derive_gap_phenotype()` + join from `--diamond-per-query`. Prereg addendum: `2026-07-21_gap_phenotype_derivation_addendum.md`. |

## Tests

`pytest phase0/tests/test_gap_niche_enrichment.py` — primary contrast, secondary-only gate, phenotype priority + join, entropy pooling.

## LRC next (science lead)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j && git pull
python phase0/p0a/56_gap_niche_enrichment.py
# defaults are Phase 2 paths; writes phase0/reports/gap_niche_enrichment.{json,md}
```

Then: hand back decision → Tier 1 (C1–C4) + D2. **Do not** launch entropy GPU extract unless `pursue_entropy_weighted_arm: true` from primary Q1.
