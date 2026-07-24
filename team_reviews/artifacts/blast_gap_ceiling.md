# Workstream C — BLAST ceiling on DIAMOND gaps vs MoE

**n_cohort:** `3471`  
**primary stratum:** `no_raw_alignment`  
**primary decision:** `mixed_recovery`  
**product_pass_authorized:** `False`  
**moe_as_default_gap_filler:** `False`

## Claim boundary

Workstream C: sequence-search ceiling on DIAMOND gaps vs MoE/BC3. Does not authorize MoE Pass or DIAMOND_MoE_BC3. Primary science = no_raw_alignment; postmask_shortfall is not a DIAMOND-speed failure.

## Primary interpretation (`no_raw_alignment`)

**thresholds provisional:** `True`  
**threshold policy:** hit_rate>=0.25 & coverage>=0.15 (and ultra contrasts) are provisional triage heuristics, not locked science

- Partial BLAST recovery; report strata without product claims.

## Phenotype counts

- `no_raw_alignment`: 3471

## Strata

### `no_raw_alignment` (n=3471)

| arm | hit_rate | coverage | precision@called | n_correct |
|-----|---------:|---------:|-----------------:|----------:|
| `BLAST_gap` | 0.299 | 0.015 | 1.000 | 52 |
| `DIAMOND_ultra_gap` | 0.188 | 0.002 | 0.833 | 5 |
| `MoE_gap` | 0.000 | 1.000 | 0.286 | 993 |
| `BC3_gap` | 0.000 | 1.000 | 0.381 | 1323 |

- `BLAST_vs_MoE`: both=7 a_only=45 b_only=986 neither=2431 (n_eval=3469)
- `BLAST_vs_BC3`: both=19 a_only=33 b_only=1304 neither=2113 (n_eval=3469)
- `MoE_vs_BC3`: both=764 a_only=229 b_only=559 neither=1917 (n_eval=3469)
- `BLAST_vs_DIAMOND_ultra`: both=3 a_only=49 b_only=2 neither=3417 (n_eval=3471)

## Forbidden

- `moe_product_pass`
- `DIAMOND_MoE_BC3`
- `blast_proves_moe_useless_without_bc3`
- `softer_blast_voting`

## Sync note

Synced to Dori from LRC job `24212432` / code `85c2e36` for GitHub (2026-07-23). Prefer LRC `phase0/reports/blast_gap_ceiling.json` as the byte-identical machine copy if a full re-copy is available later.
