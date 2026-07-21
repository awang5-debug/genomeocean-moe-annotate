# Coder reply — Tier 1 + D2 scaffold critical review (F1/F2)

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_tier1_d2_scaffold_critical_review.md`

## Fixes

| ID | Fix |
|----|-----|
| **F1** | `62` now prefers **in-memory** A from the same run (`a_snapshot_source=in_memory`). Disk `gap_niche_enrichment.json` is used **only** if fresh rebuild is not `status=ok`. Also passes F5 into the in-memory rebuild. |
| **F2** | MD now includes full **C3** genome table (rescue rate + mean lengths + Δ length). |

## Also (non-blocking)

- C2 **overall** harm rate (plus tertiles)
- Non-zero exit on missing predictions / panel mismatch
- Submit path preflight
- Tests: `phase0/tests/test_gap_niche_tier1_d2.py`

## LRC

```bash
git pull origin retrieval-based-pipeline-awang
sbatch submit/p0a/run_gap_niche_tier1_d2.sh
# then sync team_reviews/artifacts/ to Dori
```

Claim language unchanged: length provisional; no D1 / B / product Pass until stop-rule numbers.
