# Gap niche hypotheses (Workstream A deliverable)

**Date:** 2026-07-20 (amended 2026-07-21 for reviewer B1–B3)  
**Prereg:** [`2026-07-20_gap_niche_quantification_prereg.md`](2026-07-20_gap_niche_quantification_prereg.md)  
**Q4 addendum:** [`2026-07-21_gap_phenotype_derivation_addendum.md`](2026-07-21_gap_phenotype_derivation_addendum.md)  
**Analyzer:** `phase0/p0a/56_gap_niche_enrichment.py`  
**Report path:** `phase0/reports/gap_niche_enrichment.{json,md}`

## Overarching RQ

Where does MoE help when **DIAMOND and composition both fail**?  
Primary contrast: **MoE-only vs Neither**. Secondary: MoE-only vs Comp-only.

## Current sealed status

Confirmation gap predictions were **not present on Dori** at implementation time  
(`phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv` missing).

Therefore the live report decision is:

**`data_unavailable`** → **no multi-genome niche claim yet** →  
**`pursue_entropy_weighted_arm = false`** until LRC enrichment is run.

Overall gap Fail (MoE ≈ 0.39 vs composition ≈ 0.51; `beats_bc3 = False`) remains locked.

## How to emit ≤3 hypotheses (LRC) — Phase 2 paths only

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull origin retrieval-based-pipeline-awang
python phase0/p0a/56_gap_niche_enrichment.py \
  --predictions phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv \
  --metadata phase0/cds_phase2/cds_metadata.tsv \
  --f5 phase0/features_phase2/F5.npy \
  --cds-ids phase0/cds_phase2/cds_metadata.tsv \
  --diamond-per-query phase0/diamond_phase2/confirm/diamond_per_query.tsv \
  --panel phase0/data/phase2_panel_genomes.tsv \
  --out-json phase0/reports/gap_niche_enrichment.json \
  --out-md phase0/reports/gap_niche_enrichment.md
```

**Do not** use `phase0/cds/` or `phase0/features/` (Phase 1C). Script fail-closes if prediction genomes are not ⊆ confirmation panel genomes.

Then copy `decision.hypotheses` (≤3) into this file, or record the explicit stop:

> **no multi-genome MoE rescue niche under locked covariates**

## Candidate hypothesis templates (filled only after enrichment Pass rules)

1. **H_entropy_sharp_rescue** — Among composition-fail gaps, MoE rescues enrich at lower routing entropy than Neither (**only this opens Workstream B**).
2. **H_multidomain_rescue** — Among composition-fail gaps, MoE rescues enrich among multi-domain genes vs Neither.
3. **H_length_rescue** — Among composition-fail gaps, MoE rescues enrich among longer/shorter proteins vs Neither (direction from data).
4. *(optional fill)* **H_entropy_vs_comp_only** — MoE-only also lower-entropy than Comp-only (specificity only; **does not** open B).

## Synthetic validation

Unit tests in `phase0/tests/test_gap_niche_enrichment.py` cover primary contrast, secondary-only gate regression, phenotype derivation/join, and entropy-weighted pooling shape.
