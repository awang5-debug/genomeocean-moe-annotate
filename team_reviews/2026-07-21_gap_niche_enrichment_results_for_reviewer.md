# MoE gap-niche enrichment — LRC results summary (for reviewer)

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Coder tip / commits:** `8be7bc2` (A scaffold + B1–B3) → `87bd55a` (sbatch) → `4534a8b` (entropy **direction** gate fix)  
**Parent framing:** `team_reviews/2026-07-20_reviewer_summary_moe_niche_next_phase.md`  
**Critical review:** `team_reviews/2026-07-21_moe_niche_next_phase_critical_review.md`  
**Live report (LRC):** `phase0/reports/gap_niche_enrichment.{json,md}`  
**Job:** `sbatch` 24175624 (`submit/p0a/run_gap_niche_enrichment.sh`)

---

## Verdict (one line)

**Workstream A complete under corrected gate:** multi-genome **length** niche among composition-fail DIAMOND gaps; **low-entropy / Workstream B closed**. Overall gap Fail unchanged. Proceed to **Tier 1 + D2**; do **not** launch entropy-weighted GPU extract.

---

## Claim boundaries (unchanged)

- Confirmation gap gate remains **Fail** (MoE ≈ 0.39 vs composition ≈ 0.51; `beats_bc3 = False`).
- Niche enrichment ≠ product Pass; does **not** authorize `DIAMOND→MoE→BC3`.
- Primary RQ remains: where MoE helps when **DIAMOND and composition both fail** (MoE-only vs Neither).

---

## Inputs (Phase 2 paths — B1 satisfied)

| Artifact | Path |
|----------|------|
| Gap predictions | `phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv` |
| Metadata | `phase0/cds_phase2/cds_metadata.tsv` |
| F5 | `phase0/features_phase2/F5.npy` |
| DIAMOND phenotypes (Q4) | `phase0/diamond_phase2/confirm/diamond_per_query.tsv` |
| Panel subset check | `phase0/data/phase2_panel_genomes.tsv` |

Status: **ok** (not `data_unavailable` / not `panel_mismatch`).

---

## Outcome counts (confirmation DIAMOND gaps)

| Stratum | n |
|---------|--:|
| Both correct | 6792 |
| MoE-only (rescue) | 1545 |
| Comp-only | 4081 |
| Neither (double-fail) | 9002 |
| **Composition-fail gaps** (MoE-only ∪ Neither) | **10547** |
| **Pooled MoE rescue rate** | **0.146** |
| Genome-mean rescue rate | 0.140 |
| Genomes with MoE-only > 0 | 74 (Q5 replication satisfied) |

Rescues exist and are multi-genome; they remain a minority of composition-fail gaps (~15%).

---

## Gate bug on first login-node run (corrected)

**First run (login `python3`, pre-`4534a8b`):**  
`pursue_entropy_weighted_arm: True` and `H_entropy_sharp_rescue` promoted incorrectly.

**Cause:** `_same_sign_replication` treated any CI excluding 0 as a pass, **ignoring locked direction**. Q1 MoE-only − Neither entropy Δ ≈ **+0.005** (CI entirely above 0) = rescues have **higher** entropy than Neither, opposite of the preregistered **low-entropy** hypothesis.

**Fix (`4534a8b`):** primary Q1 / entropy arm require **negative** direction (CI entirely below 0, or same-sign negative replication). Secondary Comp-only entropy cannot open B alone (B2 already fixed).

**Corrected sbatch re-run (24175624):** `pursue_entropy_weighted_arm: **False**`.

---

## Corrected hypotheses (≤3)

| ID | Contrast | Keep? | Notes |
|----|----------|-------|-------|
| **H_length_rescue** | MoE-only vs Neither | **Yes — primary niche** | MoE rescues enrich among **longer** proteins vs remaining double-failures; needs sealed niche confirmation before product language |
| **H_entropy_vs_comp_only** | MoE-only vs Comp-only | Optional secondary | Specificity vs Comp-only; **does not** open Workstream B |
| ~~H_entropy_sharp_rescue~~ | MoE-only vs Neither | **No** | Data show **higher** entropy (Δ≈+0.005, 74 genomes); low-entropy story falsified |

### Q1 entropy (primary) — for the record

- contrast: `moe_only - neither`
- genome_mean_delta ≈ **+0.00525**
- CI ≈ **[0.00333, 0.00716]** (excludes 0; **wrong sign** for sharp-routing)
- genomes with both strata: **74**

### Workstream B decision

**`pursue_entropy_weighted_arm: false`**  
Do **not** tip or submit entropy-weighted GPU re-extract. Low-entropy / sharp-routing mechanism is not supported on the primary rescue contrast.

---

## What this means scientifically

1. **MoE still does not beat composition on gaps overall** (Fail locked).  
2. Among gaps where composition also fails, MoE is correct ~15% of the time (1545 / 10547), replicated across confirmation genomes.  
3. That rescue set is enriched for **longer proteins** vs remaining double-failures — the only primary covariate niche that survives the corrected gate.  
4. Rescues are **not** low-entropy relative to Neither; entropy-weighted pooling is **not** justified by A.

---

## Recommended next steps (aligned with prior reviewer approve)

### Immediate (documentation)
1. Treat this note + LRC `gap_niche_enrichment.{json,md}` as the sealed **A** deliverable.  
2. Update `team_reviews/2026-07-20_gap_niche_hypotheses.md` to match the table above (length keep; entropy-sharp drop; B closed).

### Next science work (Tier 1 + D2 — previously approved)
| ID | Task | Purpose |
|----|------|---------|
| **C1** | Case studies (≤20 MoE-only / Neither / Comp-only) with neighbors, identity, Pfam, length, phenotype | Make length niche biologically legible |
| **C2** | Harm analysis: among composition-*correct* gaps, how often MoE is wrong | Cost of any MoE-before-BC3 policy |
| **C3** | Per-genome rescue + length map | Visual Q5 / length replication |
| **C4** | Gap-phenotype × rescue crosstab (Q4 join already in A) | Link rescues to why DIAMOND abstained |
| **D2** | Oracle upper bound (always pick MoE when MoE-only, BC3 when Comp-only) | Ceiling check **before** any selective-policy tip (D1) |

### Explicitly do **not** do now
- Entropy-weighted GPU extract / `F7_entropy_weighted` as a scored view  
- Silent swap of locked `F7_pca20`  
- Product Pass language for `DIAMOND→MoE→BC3` from A alone  
- Train a selective MoE gate (D1) on confirmation genes  

### After Tier 1 + D2
- If oracle lift is small or C2 harm is large → niche is real but **not product-useful**; stop MoE-on-gaps as annotator arm.  
- If oracle lift is material and harm tolerable → tip **dev-only** selective length-conditioned policy (D1), then sealed confirmation — still not a blanket MoE gap fallback.

---

## Ask of the reviewer

1. Accept corrected A outcome: **length niche yes; entropy / Workstream B no**.  
2. Confirm proceed to **Tier 1 (C1–C4) + D2** as next coding tip.  
3. Confirm **hold** on entropy-weighted representation arm unless a *new* tip reopens it under a different preregistered mechanism.

---

## File index

| File | Role |
|------|------|
| `phase0/reports/gap_niche_enrichment.md` (LRC) | Human-readable A report |
| `phase0/reports/gap_niche_enrichment.json` (LRC) | Full enrichments + decision |
| `phase0/logs/p0a_gap_niche_24175624.out` | Corrected job log |
| `team_reviews/2026-07-21_gap_phenotype_derivation_addendum.md` | Locked Q4 rule |
| `team_reviews/2026-07-21_coder_reply_b1b2b3_fixed.md` | Pre-LRC B1–B3 reply |
| **This file** | Reviewer-facing results + next steps |
