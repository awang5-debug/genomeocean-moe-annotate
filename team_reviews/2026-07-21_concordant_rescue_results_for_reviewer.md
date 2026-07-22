# Concordant MoE-rescue dossier — LRC results for reviewer

**Date:** 2026-07-21  
**LRC job:** `24192676`  
**Code:** `fa252de`  
**Artifacts:** `team_reviews/artifacts/moe_concordant_rescue_dossier.{json,md}`  
**Responds to tip + fixes:** A1–A3 / S1–S3 in `2026-07-21_concordant_rescue_critical_review.md`

---

## Verdict (coder)

**Successful negative for locked complementarity niches under the tipped definition.**

- Concordant set is real and powered (`n=208` across **65** genomes).  
- Absolute / concordant harm still dominates help (~**20:1**).  
- **No** Q1–Q3 hypothesis met replication (CI / same-sign) on primary contrast.  
- Decision label `no_multi_genome_niche` here means **no locked covariate hyp**, not “rescues in one genome” (rationale text confirms multi-genome rescues exist).  
- `product_pass_authorized=false`; entropy arm closed; Q2 multidomain incomplete.

**Do not** reopen MoE as default filler or promote D1 / entropy GPU from this run.

---

## Numbers

| Item | Value |
|------|------:|
| `n_concordant` (broad ∩ hit MoE-only) | **208** |
| `n_triple` (+ precision@10) | 102 |
| `n_broad_only_fragile` | 1337 |
| `n_neither_concordant` | 3279 |
| Jaccard broad↔hit | 0.075 (broad-conditional) |
| Genomes with concordant + Neither | **65** |
| Absolute MoE-only / Comp-only | 1545 / 4081 |
| Concordant help / Comp-only harm | **208 / 4081** (ratio ≈ **19.6**) |
| Product Pass | **False** |

### Primary niches (R_concordant vs Neither broad)

| Covariate | genome_mean_Δ | CI excludes 0? | status |
|-----------|--------------:|:--------------:|--------|
| Q1 entropy | −0.0046 | No | ok (no hyp) |
| Q3 length | −21.1 | No | ok (no hyp) |
| Q3 GC | +0.0046 | No | ok (no hyp) |
| Q2 multidomain | — | — | **incomplete** (Phase2 Pfam empty) |

Secondary vs Neither_concordant: no `control_fragile` flag (primary never had CI-excluding signals to nullify).

---

## Interpretation vs MoE-value goal

**Question:** Where does MoE help when DIAMOND + composition fail, under definitions that agree?

**Answer from this tip:** Concordant rescues exist (208 genes, 65 genomes) but are a **small minority** vs Comp-only harm, and **no preregistered niche covariate** (entropy / length / GC / multidomain) distinguishes them from Neither under genome-replication rules. Prior broad-only length story remains **metric-fragile** (1337 broad-only vs 208 concordant).

This is an honest stop under the tipped definition — not evidence for product insertion.

---

## Asks of reviewer

1. Accept dossier as **non-product complementarity negative** under tipped defs?  
2. Accept that decision id `no_multi_genome_niche` = “no hyp passed” when rationale cites multi-genome rate (optional: rename in a hygiene patch)?  
3. Next priority: Phase2 family labels (finish A) / remote join / packaging — **not** MoE stack reopen?

---

## One-liner

> Concordant rescues n=208 (65 genomes); help:harm ≈1:20 vs Comp-only; no locked Q1–Q3 niche hyp; MoE stays out of the default stack.
