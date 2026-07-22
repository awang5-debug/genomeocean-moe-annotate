# Phase 2 post-complementarity LRC bundle checklist

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Purpose:** Finish Workstream A (family), remote-identity for B packaging, Workstream E decision package — one LRC chain.

## One-shot submit (preferred)

On LRC, from repo root after `git pull` (tipped overnight):

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
export REMOTE_MIN_HIT_RATE=0.90
bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

Tip: `team_reviews/2026-07-22_overnight_family_remote_E_tip.md`  
Acceptance: `team_reviews/2026-07-21_overnight_readiness_patch_acceptance.md`

Dry-run:

```bash
export REMOTE_MIN_HIT_RATE=0.90
DRY_RUN=1 bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

Skip already-done stages (example: HMMER already finished):

```bash
SKIP_STAGES=hmmer bash submit/p0a/run_phase2_post_complementarity_bundle.sh
```

## Stage order

| # | Stage | Submit | Wall (approx) | Writes |
|---|--------|--------|---------------|--------|
| 1 | Phase2 HMMER + metadata merge (+ `.bak`) | `run_phase2_traditional_labels.sh` | ≤48h | `labels_phase2/`, updates `cds_phase2/cds_metadata.tsv` |
| 2 | Gap family retrieval (Phase2-only) | `run_gap_family_retrieval_confirm.sh` | ≤12h | `retrieval_phase2/gap_confirm/family/` |
| 3 | Gap metric sensitivity (A multi-metric family) | `FAMILY_MODE=family_retrieval run_gap_metric_sensitivity.sh` | short | `gap_metric_sensitivity.*` |
| 4 | Remote-identity join (no-hit ≠ 0.0) | `run_join_remote_identity.sh` | ≤24h | `max_atlas_identity` on `diamond_predictions.tsv` |
| 5 | B reseal | `FORCE_REBIND=1 run_diamond_bc3_confirm_seal.sh` | short | seal with `external_packaging_complete` |
| 6 | Concordant refresh (Q2 / remote / R_family) | `run_moe_concordant_rescue_dossier.sh` | short | refreshed `moe_concordant_rescue_dossier.*` |
| 7 | E decision package | `run_phase2_decision_package.sh` | short | `phase2_decision_package.*` |

## Manual equivalents

```bash
sbatch submit/p0a/run_phase2_traditional_labels.sh
# afterok →
sbatch submit/p0a/run_gap_family_retrieval_confirm.sh
# afterok →
FAMILY_MODE=family_retrieval sbatch --export=ALL submit/p0a/run_gap_metric_sensitivity.sh
# afterok →
sbatch submit/p0a/run_join_remote_identity.sh
# afterok →
FORCE_REBIND=1 sbatch --export=ALL submit/p0a/run_diamond_bc3_confirm_seal.sh
# afterok →
sbatch submit/p0a/run_moe_concordant_rescue_dossier.sh
# afterok →
sbatch submit/p0a/run_phase2_decision_package.sh
```

## Accept checks

- [ ] `labels_phase2/family_labels_hmmer.tsv` exists; metadata has `.pre_family_merge.bak.tsv`
- [ ] Family retrieval did **not** use Phase1 HMMER
- [ ] `gap_metric_sensitivity.json` has `family_hit_at_10` + `family_precision_at_10_ge_0.5`; `strengthen_sealed_fail_allowed` only if none beat BC3
- [ ] Remote join: no-hit rows have **empty** identity (not 0.0); provenance reports hit_rate
- [ ] Seal `remote_identity_populated=true` and `external_packaging_complete=true`
- [ ] Concordant refresh: Q2 not incomplete solely for missing Pfam; remote slice excludes missing identity; E reads `n_concordant=208` (or refreshed n)
- [ ] `phase2_decision_package.json`: product Pass, MoE default filler false, concordant non-Pass with real n_concordant

## Sync back to Dori

```bash
rsync -avP \
  /global/scratch/users/awang5/genomeocean-moe-j/team_reviews/artifacts/phase2_decision_package.{md,json} \
  /global/scratch/users/awang5/genomeocean-moe-j/team_reviews/artifacts/phase2_diamond_bc3_confirm.{md,json} \
  /global/scratch/users/awang5/genomeocean-moe-j/team_reviews/artifacts/gap_metric_sensitivity.{md,json} \
  awang5@dori:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/team_reviews/artifacts/
```

## Forbidden (unchanged)

MoE Pass · `DIAMOND_MoE_BC3` · D1 · entropy GPU · panel expansion · selling broad-only niches after concordant null
