# MoE complementarity — concordant rescue tip (non-product)

**Date:** 2026-07-21  
**Status:** **TIPPED for analysis** (science lead initials below)  
**Parent:** `team_reviews/2026-07-21_workstream_b_seal_critical_review.md`  
**Product seal:** `DIAMOND_BC3` Pass remains; MoE **not** default gap filler  
**Code:** `phase0/p0a/67_moe_concordant_rescue_dossier.py`

---

## Tip line (science lead)

```text
Tip: AW  Date: 2026-07-21
Authorize: concordant MoE-rescue complementarity dossier (non-product)
Universe: sealed confirmation DIAMOND gaps
Primary value set: R_concordant = MoE-only(broad_mv_k10) ∩ MoE-only(hit_at_10)
Primary contrast: R_concordant vs Neither(broad_mv_k10)
Amend: also report R_concordant vs Neither(broad)∩Neither(hit);
concordant help/harm vs Comp-only; underpowered => no niche hyp IDs;
expected |R_concordant| ~200 (not Jaccard×1545).
Report also: precision@10∩, help/harm, Q1–Q5 niches, power floors
FORBID: MoE product Pass, DIAMOND_MoE_BC3, D1, entropy GPU, panel expansion
Entropy: descriptive tertiles on ALL levels; do NOT reopen entropy-weighted arm
Primary metrics: unweighted locked defs; purity/confidence = supporting only
LRC authorized after 67 A1–A3 patch
```

---

## 0. Non-negotiables

- Overall MoE-vs-BC3 gap Fail stands under completed Workstream A defs.  
- `DIAMOND_BC3` product Pass unchanged; MoE stays out of the default stack.  
- This tip authorizes **characterization only** — never product Pass from niches.  
- No D1 length shipping rule; no entropy-weighted GPU re-extract; no panel growth.  
- Family `family_mv_k10` remains incomplete until Phase2 labels exist — report incomplete, do not skip other defs.

---

## 1. Goal (operational)

**Where does MoE still help when DIAMOND and composition both fail, under definitions that agree?**

Not: beats BC3 on all gaps.  
Not: broad-MV–only enrichments after Jaccard showed metric fragility.

---

## 2. Locked definitions

### Universe

Confirmation-panel formal **DIAMOND gaps** (same IDs as sealed gap run).

### Success metrics (all reported; no cherry-pick)

| ID | Role |
|----|------|
| `broad_mv_k10` | Sealed historical primary |
| `hit_at_10` | Mandatory supporting |
| `precision_at_10_ge_0.5` | Mandatory supporting |
| `family_mv_k10` | Incomplete until Phase2 family labels |

### Strata (per definition)

| Stratum | Definition |
|---------|------------|
| MoE-only | MoE correct ∩ BC3 wrong |
| Neither | both wrong (**primary control**) |
| Comp-only | MoE wrong ∩ BC3 correct (harm control) |
| Both | descriptive |

### Concordant sets

```text
R_concordant = MoE-only(broad_mv_k10) ∩ MoE-only(hit_at_10)
R_triple     = R_concordant ∩ MoE-only(precision_at_10_ge_0.5)   # supporting
R_broad_only = MoE-only(broad) \ MoE-only(hit)                 # metric-fragile residual
```

**Primary niche contrast:** `R_concordant` vs **Neither under `broad_mv_k10`**.

**Secondary control (always report):**  
`Neither_concordant = Neither(broad) ∩ Neither(hit)`; contrast `R_concordant` vs `Neither_concordant`.  
If primary Q1–Q5 signals are not replicated, label niches **control-fragile**.

**Primary retrieval / vote path:** **unweighted** locked defs (same as Workstream A).  
Confidence / `topk_broad_purity` = supporting stratum only.

---

## 3. Niche panel (Q1–Q5 on concordant contrast)

All five required; no post-hoc covariates.

| ID | Covariate | Notes |
|----|-----------|-------|
| Q1 | Routing entropy | Continuous Δ + **tertiles (low/mid/high) for all levels** — descriptive; does **not** reopen entropy arm |
| Q2 | Broad class / multidomain | Family incomplete until labels |
| Q3 | `aa_length`, `gc_content` | Continuous + tertiles |
| Q4 | DIAMOND gap phenotype | Locked derivation from confirm `diamond_per_query` |
| Q5 | Organism | Per-`genome_id` replication (≥2); genus rollup supporting |

Statistics: genome-mean deltas + CI when ≥3 genomes; else same-sign ≥2 genomes. Categorical levels need **n ≥ 20** for interpretive wording.

---

## 4. Power floors (fail-closed)

| Check | Floor | If unmet |
|-------|------:|----------|
| `n(R_concordant)` | ≥ 50 | `underpowered_concordant`; descriptive only; **`hypotheses=[]` / `underpowered_stop`** |
| Categorical level n | ≥ 20 | no interpretive wording |
| Genomes with concordant + Neither | ≥ 2 (≥3 for t-CI) | no multi-genome niche claim |

Expected `|R_concordant| ≈ J(|A|+|B|)/(1+J) ≈ **~208**` from sealed counts (not Jaccard×1545).

---

## 5. Controls

1. Neither(broad) — primary  
2. **Neither_concordant** = Neither(broad) ∩ Neither(hit) — secondary; control-fragile if primary signals vanish  
3. Absolute help/harm + **concordant help vs Comp-only harm**  
4. `R_broad_only` must not be sold as concordant niches  
5. D2 oracle ceiling (reuse)  
6. `product_pass_authorized=false`; `pursue_entropy_weighted_arm=false` always  
7. Q2 multidomain **incomplete** until Phase2 Pfam/domain flags (no silent Δ=0)

---

## 6. Deliverables

- `phase0/reports/moe_concordant_rescue_dossier.{json,md}`  
- `team_reviews/artifacts/moe_concordant_rescue_dossier.*`  
- ≤3 descriptive niche hypotheses **or** underpowered / no multi-genome stop  

## 7. Out of scope

Hidden GO arm, protein-LM, full E packaging, Phase2 family pipeline (parallel), remote-identity join (hygiene for “complete” seal).
