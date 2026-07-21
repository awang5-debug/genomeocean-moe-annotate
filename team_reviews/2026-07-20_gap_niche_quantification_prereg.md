# Gap niche quantification — preregistered covariates (Workstream A)

**Date:** 2026-07-20 (amended same day for RQ alignment)  
**Branch:** `retrieval-based-pipeline-awang`  
**Status:** locked for analysis (hypothesis generation only)  
**Parent plan:** Niche quantification + entropy-weighted representations

## Overarching research question (this phase)

**Where does MoE help when DIAMOND and composition both fail?**

Operationally: among formal DIAMOND gap genes where composition is wrong, characterize genes where MoE is correct (**MoE-only** = DIAMOND fail ∩ composition fail ∩ MoE success), versus genes where both remain wrong (**Neither**).

## Claim boundaries

- Overall confirmation gap gate remains **Fail** (`beats_bc3 = False`; MoE ≈ 0.39 vs composition ≈ 0.51).
- This tip authorizes **enrichment / niche quantification** on sealed confirmation gap genes only.
- It does **not** authorize shipping `DIAMOND→MoE→BC3`, swapping the locked MoE view, or reopening G1/G2.
- At most **≤3** niche hypotheses may be promoted to a confirmation tip after this analysis (or an explicit **no multi-genome niche** stop).

## Outcome definition (gene-level, formal gaps only)

On confirmation-panel DIAMOND gap genes with paired MoE (`MoE_gap` / `F7_pca20`) and composition (`BC3_aa`) predictions:

| Stratum | Definition | Role in this phase |
|---------|------------|--------------------|
| **MoE-only** | MoE correct, composition incorrect | **Rescue** (target niche) |
| **Neither** | both incorrect | **Remaining double-failures** (primary control) |
| Comp-only | composition correct, MoE incorrect | Composition-unique wins (secondary) |
| Both | both correct | Descriptive only |

**Composition-fail gaps** = MoE-only ∪ Neither.  
**MoE rescue rate** = |MoE-only| / |composition-fail gaps|.

### Locked contrasts

| Priority | Contrast | Scientific question |
|----------|----------|---------------------|
| **Primary** | **MoE-only vs Neither** | When composition fails on a gap, what distinguishes MoE rescues from remaining failures? |
| Secondary | MoE-only vs Comp-only | Are rescues also distinct from composition-unique successes (specificity)? |

Do **not** treat MoE-only vs Comp-only as the primary RQ: that contrast mixes “MoE better than composition when both can win” with the double-failure niche.

## Locked niche quantifiers (exactly these five; no fishing)

Compute all five. Do not add post-hoc covariates after seeing winners.

### Q1 — Routing sharpness (entropy)

- **Primary:** mean of F5 per-layer top-1 histogram entropy (F5 trailing 12 dims), if F5 is alignable to gap query IDs.
- **Fallback:** `routing_entropy_mean` from F10 / metadata if present.
- **Hypothesis direction:** MoE rescues enrich at **low** entropy (decisive routing) vs Neither.
- **Summary:** MoE-only vs Neither mean difference + genome-clustered 95% CI; secondary MoE-only vs Comp-only for specificity.

### Q2 — Label / family structure

- Broad class (`broad_label`) and primary family (`primary_family_label` / Pfam) of the query.
- Atlas support: count of atlas genes sharing the true broad label (if atlas membership table available); else skip with `status=incomplete`.
- Multi-domain flag from multi-Pfam in `domain_architecture` / `pfam_ids`.
- **Hypothesis:** MoE rescues enrich in rare or multi-domain families relative to Neither.

### Q3 — Sequence difficulty

- `aa_length` (or `nt_length`), `gc_content`, hard-identity cluster size if present (`cluster_70` / equivalent).
- Remote-identity stratum vs atlas if recorded on the prediction / eval row.
- **Hypothesis:** MoE rescues enrich among longer and/or compositionally unusual genes vs Neither.

### Q4 — DIAMOND weakness phenotype

- **Source:** join confirmation `phase0/diamond_phase2/confirm/diamond_per_query.tsv` (predictions lack phenotype columns).
- **Locked derivation:** see `team_reviews/2026-07-21_gap_phenotype_derivation_addendum.md` — first-match priority  
  `no_raw_alignment` > `postmask_shortfall` > `low_bitscore` > `low_qcov` > `abstain` > `unknown_fail_closed`.
- **Hypothesis:** MoE rescue rate among composition-fail gaps differs by phenotype (report all phenotypes present; do not drop levels post-hoc).

### Q5 — Genome replication

- Per-confirmation-genome counts for MoE-only, Neither, Comp-only, Both.
- Per-genome MoE rescue rate among composition-fail gaps.
- **Gate for any niche claim:** enrichment direction must replicate in **≥2 genomes** (genome-clustered), not a single genome.

## Statistics (locked)

- Continuous covariates: genome-mean of gene-level MoE-only mean minus Neither mean (primary); same for Comp-only (secondary); 95% CI via genome t-interval (n_genomes − 1 df) when ≥3 genomes have both strata; else report point estimate + require **same-sign deltas across ≥2 genomes** for hypothesis promotion.
- Categorical covariates: per-level MoE-only fraction among (MoE-only ∪ Neither) for primary; require ≥20 genes in a level before interpretive wording.
- Multiple testing: these five families are preregistered; report all. Do not declare Pass from unadjusted p-values alone — use CI exclusion of 0 **or** same-sign ≥2-genome replication (when CI unavailable) + Q5 replication.

## Inputs

| Artifact | Role |
|----------|------|
| `phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv` | Paired gap outcomes |
| `phase0/cds_phase2/cds_metadata.tsv` | Genome, GC, length, labels, domains (Phase 2 — not `cds/`) |
| `phase0/features_phase2/F5.npy` + cds_id alignment | Q1 entropy |
| `phase0/diamond_phase2/confirm/diamond_per_query.tsv` | Q4 phenotype derivation |
| `phase0/data/phase2_panel_genomes.tsv` | Confirmation genome subset check |

## Deliverables

1. `phase0/reports/gap_niche_enrichment.json` + `.md` from `phase0/p0a/56_gap_niche_enrichment.py`
2. ≤3 niche hypotheses **or** explicit stop: “no multi-genome MoE rescue niche under locked covariates”
3. Decision note for Workstream B: pursue entropy-weighted re-extract **only if** Q1 supports low-entropy enrichment on the **primary** contrast (MoE-only vs Neither) with Q5 replication. Secondary Comp-only entropy support **must not** alone open the gate.

## Out of scope

- New PCA ranks, router ablations, or unlisted covariates
- Promoting any niche to a product gate without a separate confirmation tip
- Replacing frozen `F7_pca20` with entropy-weighted pooling inside this tip
