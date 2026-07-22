# Concordant rescue LRC results — critical review

**Date:** 2026-07-21  
**Responds to:** `team_reviews/2026-07-21_concordant_rescue_results_for_reviewer.md`  
**Artifact checked:** `team_reviews/artifacts/moe_concordant_rescue_dossier.{json,md}`  
**LRC job (claimed):** `24192676` · code `fa252de`

---

## Verdict

**Accept as a powered non-product complementarity negative under the tipped definition.**

Concordant MoE rescues exist (n=208, 65 genomes) but are **not** a product niche and **not** explained by locked Q1–Q3 covariates. MoE remains **out of the default stack**. Do **not** reopen `DIAMOND_MoE_BC3`, D1, or entropy GPU.

---

## Number verification (spot-check)

| Claim | Artifact | Match |
|-------|----------|:-----:|
| n_concordant = 208 | sets | ✓ |
| n_triple = 102; n_broad_only = 1337 | sets | ✓ |
| Neither_concordant = 3279 | sets | ✓ |
| Jaccard broad↔hit ≈ 0.075 | jaccard | ✓ |
| Genomes with both strata = 65 | niches | ✓ |
| Absolute 1545 / 4081 | help_harm_absolute | ✓ |
| Concordant help:harm 208:4081 ≈ 19.6 | help_harm_concordant_vs_comp_only | ✓ |
| Q1 Δ≈−0.0046; CI includes 0 | niches | ✓ |
| Q3 length Δ≈**−21**; CI includes 0 | niches | ✓ |
| Q3 GC null | niches | ✓ |
| Q2 multidomain incomplete | niches | ✓ |
| Secondary Neither_concordant present; control_fragile empty | niches_secondary | ✓ |
| `product_pass_authorized=false`; entropy arm false; hyps `[]` | decision | ✓ |
| `status=powered` | — | ✓ |

A1–A3 / S1–S3 from the tip review appear implemented.

---

## Answers to coder asks

| Ask | Answer |
|-----|--------|
| 1. Accept as non-product complementarity negative? | **Yes.** |
| 2. `no_multi_genome_niche` = “no hyp” despite multi-genome rescues? | **Accept with caveat** — ID is misleading. Optional hygiene rename to `no_locked_covariate_niche` / `covariate_null_multi_genome_rescues`. Rationale text is already clear; do not over-read the ID. |
| 3. Next = family / remote / packaging, not MoE reopen? | **Yes.** |

---

## Scientific reading (harsh but fair)

### What the tip asked

Where does MoE help when DIAMOND + composition fail **and** broad MV agrees with hit@10?

### What the data show

1. **Existence:** 208 concordant rescues across 65 confirmation genomes — real, multi-genome, above power floor.  
2. **Scale:** vs Comp-only harm, help is ~**1:20**. Oracle lift vs always-BC3 remains ~7 pp on all gaps. No insertion policy is justified.  
3. **Covariates:** Entropy, length, GC do **not** separate concordant rescues from Neither (CIs include 0). Multidomain still untestable.  
4. **Metric fragility of prior story:** 1337 broad-only “rescues” vs 208 concordant; old **+35 aa** enrichment does **not** hold on the concordant set (point estimate **−21 aa**, NS). Fig9-style “longer rescues” must not be sold as definition-robust.  
5. **Q4:** Phenotype rescue rates among primary contrast remain tiny (~2–4.5%); no shipping phenotype rule.  
6. **Secondary control:** Neither_concordant does not flip a CI-excluding primary signal (none existed) — good; no control-fragile drama.

### What this does *not* show

- MoE never helps (it helps on 208 genes under this def).  
- MoE is product-ready.  
- All possible complementarity is exhausted (family-complete A, hidden, protein-LM, multi-tool inconclusive still open as **non-product** arms).

---

## Criticisms (non-blocking)

1. **`niches_claimable=True`** with **zero** hyps is easy to misread. Prefer `power_floors_met=True` + `niche_hypotheses_passed=False` in future MD banners.  
2. **Decision ID** `no_multi_genome_niche` conflicts with “rescues across 65 genomes” — rename when convenient.  
3. Talks/posters: retire broad-only length niche as primary complementarity evidence; cite concordant null instead.

---

## Locked claim language

> Under the tipped concordant definition (MoE-only on broad MV ∩ hit@10 vs Neither), Phase 2 confirmation yields **208** multi-genome rescues but **no** locked entropy/length/GC niche and ~**20:1** Comp-only harm:concordant help. MoE remains unauthorized as the default DIAMOND-gap filler (`DIAMOND_BC3` Pass unchanged). Prior broad-only length enrichment is **metric-fragile**.

---

## Next steps (ordered)

1. **Accept** this dossier as sealed complementarity negative (sync/commit artifacts if not already).  
2. **Hygiene (optional):** rename decision id / clarify `niches_claimable` banner.  
3. **Phase2 family/Pfam labels** → finish Workstream A (all four defs).  
4. **Remote-identity join** → `external_packaging_complete` for B.  
5. **Workstream E packaging** — one decision doc: `DIAMOND_BC3` Pass + MoE gap Fail + concordant negative + explicit non-claims.  
6. **Optional later:** hidden (C) / protein-LM (D) as mechanism ceilings — still non-Pass unless a new tip.

### Still forbidden

MoE product Pass · `DIAMOND_MoE_BC3` · length D1 · entropy GPU · panel expansion · cherry-picking broad-only niches after this null.
