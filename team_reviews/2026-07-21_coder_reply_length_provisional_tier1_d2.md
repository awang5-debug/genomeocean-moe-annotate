# Coder reply — gap niche results critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_gap_niche_enrichment_results_critical_review.md`

## Accept

- Workstream B closed (higher entropy vs Neither; low-entropy / `F7_entropy_weighted` falsified).
- Length niche is **provisional only** until effect size + confounders.
- Next = Tier 1 (C1–C4) + D2; no D1 / entropy GPU / product Pass.

## Fixes in this tip

| Reviewer point | Action |
|----------------|--------|
| C1 length underspecified | `56` now reports genome-mean Δ, CI, pooled stratum means, #genomes with ±Δ; MD prints full Q1–Q4 |
| C2 confounders | `62_gap_niche_tier1_d2.py`: Q2/GC snapshot, C4 phenotype table, length Δ **within** phenotype and multidomain |
| C3 secondary entropy | Demoted to `secondary_notes` footnote with numbers; not a co-equal hypothesis |
| C4/C6 sync | Job writes copies under `team_reviews/artifacts/` (tracked for Dori/git); also scp one-liner below |
| C5 usefulness | D2 oracle + C2 harm **by length tertile** before any D1 |

## LRC (after push/pull)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
sbatch submit/p0a/run_gap_niche_tier1_d2.sh
```

Then sync artifacts to Dori (pick one):

```bash
# on LRC — copy into git tree then commit from Dori after rsync/scp
scp team_reviews/artifacts/gap_niche_enrichment.json \
    team_reviews/artifacts/gap_niche_enrichment.md \
    team_reviews/artifacts/gap_niche_tier1_d2.json \
    team_reviews/artifacts/gap_niche_tier1_d2.md \
    <dori-host>:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/artifacts/
```

Or from LRC commit `team_reviews/artifacts/` if that remote workflow is preferred.

## Claim language until Tier 1+D2 lands

- MoE still loses on gaps overall.
- Sharp-routing niche: **out**.
- Length-linked rescue: **provisional hypothesis**, not a defined / product niche.
