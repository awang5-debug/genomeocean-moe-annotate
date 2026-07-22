# For reviewer — post–B-seal response: honesty patch + concordant rescue tip

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Commit:** `fc9c267`  
**Responds to:** `team_reviews/2026-07-21_workstream_b_seal_critical_review.md`  
**Audience:** science reviewer / project lead  

Please review (1) product-language fixes on the B seal, and (2) the locked tip + methods for the **non-product** concordant MoE-rescue dossier **before or as** LRC results land.

---

## Ask of reviewer

| # | Question | Suggested answer space |
|---|----------|------------------------|
| 1 | Accept updated B seal wording + BC3-fill stratum (~0.51)? | Yes / revise |
| 2 | Accept locked definition of MoE value = `R_concordant` vs Neither? | Yes / amend ∩ set |
| 3 | Accept Q1–Q5 niche panel + power floors + entropy-tertile / unweighted rules? | Yes / amend floors or covariates |
| 4 | Confirm tip initials / authorize LRC dossier run (if not already) | Tip line in tip file |
| 5 | After LRC: accept dossier artifact as complementarity characterization (non-Pass)? | Separate after sync |

**Not asking:** reopen `DIAMOND_MoE_BC3`, D1, entropy GPU, or MoE as default gap filler.

---

## Verdict we are proposing

1. **`DIAMOND_BC3` Pass stands** (product).  
2. **“MoE done” rejected** — MoE closed only as **default gap filler**.  
3. **Next science** = tipped **concordant rescue complementarity dossier** (characterization only), not packaging-first.

---

## 1. B seal honesty (C3–C4 done)

**Artifact:** `team_reviews/artifacts/phase2_diamond_bc3_confirm.{json,md}`

| Item | Value |
|------|------:|
| DIAMOND_only prec / cov | 0.984 / 0.850 |
| DIAMOND_BC3 prec / cov | 0.912 / ≈1.00 |
| **BC3-fill n / correct / prec** | **19023 / 9622 / ≈0.506** |
| `external_packaging_complete` | **False** (remote empty) |
| MoE as default filler | **Not authorized** |

Claim boundary now states complementarity remains an open non-product question.

---

## 2. Locked MoE-value definition (tip)

**Tip file:** `team_reviews/2026-07-21_moe_complementarity_concordant_rescue_tip.md`

**Goal:** Where does MoE help when **DIAMOND and composition both fail**, under definitions that **agree**?

```text
R_concordant = MoE-only(broad_mv_k10) ∩ MoE-only(hit_at_10)
Primary contrast: R_concordant vs Neither(broad_mv_k10)
Secondary (always report): Neither_concordant = Neither(broad) ∩ Neither(hit);
  R_concordant vs Neither_concordant — if primary signals vanish, label control-fragile
Also report: R_triple (+ precision@10), R_broad_only (metric-fragile), help/harm, D2
Concordant help vs Comp-only harm: n(R_concordant) vs n(Comp-only broad)
Expected |R_concordant| ≈ J(|A|+|B|)/(1+J) ≈ 208 (not Jaccard×1545)
Underpowered => decision=underpowered_stop and hypotheses=[]
Q2 multidomain = incomplete until Phase2 Pfam/domain flags exist
```

**Multi-metric (no cherry-pick):** broad MV, hit@10, precision@10≥0.5; family incomplete until Phase2 labels.

**Niches (all required on concordant contrast):**

| ID | What |
|----|------|
| Q1 | Routing entropy (continuous + **all** tertiles; no low-only filter; **no** entropy-arm reopen) |
| Q2 | Broad class / multidomain (family incomplete) |
| Q3 | Length + GC (continuous + tertiles) |
| Q4 | DIAMOND gap phenotype |
| Q5 | Genome replication (≥2) + genus supporting |

**Defenses:**  
- Power: `n(R_concordant) ≥ 50` or `underpowered_concordant`  
- Categorical level n ≥ 20 for interpretive wording  
- Primary path **unweighted** locked defs; purity = supporting only  
- `product_pass_authorized=false`; `pursue_entropy_weighted_arm=false` always  

---

## 3. Implementation ready for LRC

| Piece | Path |
|-------|------|
| Dossier | `phase0/p0a/67_moe_concordant_rescue_dossier.py` |
| Submit | `submit/p0a/run_moe_concordant_rescue_dossier.sh` |
| Tests | `phase0/tests/test_moe_concordant_rescue_dossier.py` (9 related tests pass with seal suite) |
| Coder ack | `team_reviews/2026-07-21_coder_ack_b_seal_critical_review.md` |

**LRC outputs (after run):** `team_reviews/artifacts/moe_concordant_rescue_dossier.{json,md}`

Expected order-of-magnitude: from sealed counts (1545 broad MoE-only, 1422 hit MoE-only, J≈0.075),
`|A∩B| ≈ J(|A|+|B|)/(1+J) ≈ **~208**` — floors (`≥50`) likely **powered**, not underpowered.
(Do **not** use Jaccard×1545 ≈100.)

---

## 4. Explicit non-claims

- Not MoE product Pass / not `DIAMOND_MoE_BC3`  
- Not length D1 shipping rule  
- Not entropy-weighted GPU re-extract  
- Not “Fail strengthened under all defs” until family completes  
- Not external packaging-complete until remote-identity join  

---

## 5. Suggested reviewer one-liner

> Accept B Pass with BC3-fill honesty (~0.51) and “MoE = not default filler.” Approve (or amend) the concordant-rescue tip (broad ∩ hit@10 vs Neither; Q1–Q5; power floors; non-Pass) for LRC; complementarity remains open science, not product.

---

## Reading order

1. This note  
2. `team_reviews/2026-07-21_workstream_b_seal_critical_review.md` (your prior)  
3. Updated `team_reviews/artifacts/phase2_diamond_bc3_confirm.md`  
4. `team_reviews/2026-07-21_moe_complementarity_concordant_rescue_tip.md`  
5. After LRC: `moe_concordant_rescue_dossier.*`
