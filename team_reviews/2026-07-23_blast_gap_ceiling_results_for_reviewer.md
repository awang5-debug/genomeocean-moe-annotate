# For reviewer — Workstream C results: BLAST ceiling on DIAMOND gaps

**Date:** 2026-07-23  
**Status:** **LRC complete** (primary cohort) · non-product  
**Branch:** `retrieval-based-pipeline-awang`  
**Code at run:** `85c2e36` (B1–B3 amendments + atlas join smoke)  
**LRC job:** `24212432` (COMPLETED)  
**Tip:** `team_reviews/2026-07-22_blast_vs_moe_on_diamond_gaps_tip.md`  
**Pre-LRC review:** `team_reviews/2026-07-22_blast_gap_ceiling_critical_review.md` (B1–B3 accepted and shipped)  
**Machine report:** `phase0/reports/blast_gap_ceiling.md` (+ `.json`) on LRC  
**Team copy:** `team_reviews/artifacts/blast_gap_ceiling.md` (+ `.json`) on LRC  

---

## Ask of reviewer

| # | Question | Suggested answer space |
|---|----------|------------------------|
| 1 | Accept primary decision **`mixed_recovery`** (provisional thresholds)? | Yes / rename / require more metrics |
| 2 | Accept reading: under-search is **partial** (BLAST hit_rate ~0.30) but **does not** clear 57 gates often enough to explain MoE (coverage ~1.5%)? | Yes / amend |
| 3 | Accept that **MoE and BC3 still dominate correct labels** on this stratum vs BLAST, with **BC3 > MoE**? | Yes / reframe |
| 4 | Close Workstream C primary as **non-product**; no MoE Pass / no `DIAMOND_MoE_BC3` from this arm? | Yes / hold for all-gap secondary |
| 5 | Next: optional `COHORT=all_gaps` secondary only, vs stop C and wait on family/remote/E? | Secondary / stop / other |

**Not asking:** MoE as default gap filler, product Pass, D1, entropy GPU, panel expansion, or treating `postmask_shortfall` as DIAMOND-speed failure.

---

## Executive verdict

**Workstream C primary is complete.** On confirmation gaps with phenotype **`no_raw_alignment`** (n=3471):

1. **BLAST finds raw hits DIAMOND missed** on ~30% of genes → some sensitivity-for-speed / under-search signal is real.  
2. **Almost none of those hits become traditional fills** under the same Phase2 gates (`is_gap==0`): BLAST coverage ≈ **1.5%** (52 calls).  
3. **DIAMOND `--ultra-sensitive` does not close the gap** to BLAST on hits, and barely calls under gates.  
4. **MoE and especially BC3 still produce far more correct labels** on this stratum than BLAST.  
5. Auto-decision **`mixed_recovery`** matches the tip decision table. **No product claim.** Flags: `product_pass_authorized=false`, `moe_as_default_gap_filler=false`.

**One-liner for the team:** BLAST shows partial under-search on hard DIAMOND no-hit gaps, but gated BLAST does **not** replace MoE/BC3 here — and composition still leads MoE on correct count.

---

## Methods (as run — locked)

| Item | Value |
|------|--------|
| Cohort | `COHORT=primary` → phenotype `no_raw_alignment` only |
| n | **3471** |
| Atlas | **57 eligible development** (omit `--atlas-members`; B1) |
| BLAST | NCBI blastp 2.14.1+; no `-parse_seqids`; sseqid normalize + **atlas join smoke OK** (B2) |
| Ultra | DIAMOND `--ultra-sensitive` |
| Postmask / MV | Shared with `57` (topk=10, bitscore≥50, qcov≥0.5, confirmation `exclude_same_genus=false`) |
| Compare gates | Sequence arms called/correct require **`is_gap==0`**; hit_rate uses `n_raw_hits>0` (B3) |
| MoE / BC3 | Sealed gap prediction TSVs |
| Interpret thresholds | Marked **provisional heuristics** in package |

Provenance (LRC): `phase0/retrieval_phase2/gap_ceiling/blast_gap_ceiling.provenance.json`  
Search log (abbrev.): `atlas_join_smoke ok: queries=10 with_hits=10 joinable=42`; `BLAST_gap hit_rate=0.299 called=52`; `DIAMOND_ultra_gap hit_rate=0.188 called=6`.

---

## Primary results (`no_raw_alignment`, n=3471)

### Arm summary

| Arm | hit_rate | coverage (`is_gap==0` or abstain gate) | precision@called | n_correct |
|-----|---------:|-----------------------------------------:|-----------------:|----------:|
| `BLAST_gap` | **0.299** | **0.015** | 1.000 | **52** |
| `DIAMOND_ultra_gap` | 0.188 | 0.002 | 0.833 | 5 |
| `MoE_gap` | 0.000* | 1.000 | 0.286 | **993** |
| `BC3_gap` | 0.000* | 1.000 | 0.381 | **1323** |

\*MoE/BC3 `hit_rate` is not a sequence-search metric (no `n_raw_hits`); coverage/precision use sealed abstain semantics.

### Contingency (broad correct, evaluable pairs)

| Contrast | both | a_only | b_only | neither | n_eval |
|----------|-----:|-------:|-------:|--------:|-------:|
| BLAST vs MoE | 7 | 45 | **986** | 2431 | 3469 |
| BLAST vs BC3 | 19 | 33 | **1304** | 2113 | 3469 |
| MoE vs BC3 | 764 | 229 | 559 | 1917 | 3469 |
| BLAST vs DIAMOND-ultra | 3 | 49 | 2 | 3417 | 3471 |

### Package decision

```text
primary_decision = mixed_recovery
thresholds_are_provisional_heuristics = true
note = Partial BLAST recovery; report strata without product claims.
```

Maps to tip table row: BLAST recovers some alignments but **does not** dominate MoE/BC3 on gated correct labels → **not** “under-searched gaps justify traditional-only fill,” and **not** “BLAST empty like DIAMOND.” Middle outcome = mixed.

---

## Interpretation (claim-safe)

### What this supports
- **Partial under-search:** On genes where Phase2 DIAMOND had **no raw hit**, BLAST still returns raw hits ~30% of the time (ultra ~19%). Sensitivity-for-speed is not zero.  
- **Gate gap:** Same 57 bitscore/qcov/topk rules leave BLAST almost entirely in formal gap (`is_gap==1`) despite hits → “found a homolog” ≠ “traditional fill.”  
- **Ultra ≠ BLAST:** Ultra recovers fewer hits and almost no gated calls → “need BLAST” is not synonymous with “need more DIAMOND sensitivity” on this stratum, but neither becomes a product fill path from these numbers alone.  
- **MoE niche vs BLAST:** MoE has many more correct labels than BLAST on this set (993 vs 52; MoE-only correct 986 vs BLAST-only 45).  
- **BC3 still leads MoE** on correct count (1323 vs 993) — consistent with sealed gap niche story (composition strong; MoE not default filler).

### What this does **not** support
- MoE Pass / MoE as default gap filler  
- `DIAMOND_MoE_BC3`  
- “BLAST proves MoE useless” (forbidden; BC3 comparison required and BC3 wins on count)  
- “DIAMOND gaps are mostly under-search” as a product redesign driver from primary alone  
- Softening BLAST voting to inflate recovery  

### Careful one-liners (for talk / email)

| Avoid | Prefer |
|-------|--------|
| “MoE beats BLAST on DIAMOND gaps” (unqualified) | “On `no_raw_alignment` gaps, MoE yields far more **gated-correct labels** than BLAST; BLAST still finds more **raw hits** than DIAMOND-ultra.” |
| “BLAST fixes under-search” | “BLAST hit_rate ~0.30 but gated coverage ~1.5% → mixed_recovery.” |
| “Composition irrelevant” | “BC3 still has the most correct labels on this stratum.” |

---

## QC / B1–B3 compliance

| ID | Requirement | Evidence |
|----|-------------|----------|
| B1 | Atlas = 57 eligible development, not 60 members | Log: `atlas_policy=57_eligible_development (omit --atlas-members)` |
| B2 | No false empty ceiling from sseqid | Smoke: `atlas_join_smoke ok`; hit_rate ≫ 0 |
| B3 | Sequence-arm called/correct via `is_gap==0` | Report coverage ≪ hit_rate for BLAST; package marks thresholds provisional |
| Product | No Pass | `product_pass_authorized=false` |

---

## Artifacts (LRC paths)

```text
phase0/reports/blast_gap_ceiling.md
phase0/reports/blast_gap_ceiling.json
team_reviews/artifacts/blast_gap_ceiling.md
team_reviews/artifacts/blast_gap_ceiling.json
phase0/retrieval_phase2/gap_ceiling/
  BLAST_gap_predictions.tsv
  BLAST_gap_per_query.tsv
  DIAMOND_ultra_gap_predictions.tsv
  DIAMOND_ultra_gap_per_query.tsv
  cohort_query_ids.tsv
  cohort_phenotypes.tsv
  blast_gap_ceiling.provenance.json
phase0/logs/p0a_blast_gap_ceiling_24212432.{out,err}
```

To sync to Dori/GitHub (when ready):

```bash
# on LRC
cp phase0/reports/blast_gap_ceiling.md team_reviews/artifacts/
cp phase0/reports/blast_gap_ceiling.json team_reviews/artifacts/
# then commit/push artifacts + this summary from Dori after copy, or add/commit on LRC if that is your workflow
```

---

## Next steps (proposed)

| Priority | Action | Owner | Notes |
|----------|--------|-------|-------|
| **P0** | Accept / amend this results read | Reviewer | Primary C closed pending your call |
| **P1** | Finish HMMER → family / remote / E overnight chain | Coder | Separate; HMMER wall / resume in flight — do not block on C |
| **P2** | Optional: `COHORT=all_gaps` secondary strata | Coder | Only if reviewer wants phenotype-wide ceiling; not required for primary |
| **P2** | Optional: hit@10 / precision@10 package fields | Coder | Non-blocking from critical review |
| **P3** | Do **not** tip MoE Pass or BLAST-on-gaps as product from C alone | Lead | Locked |
| **P3** | If revisiting under-search: focus on why hits fail gates (bitscore/qcov/topk), not softer voting | Science | Research-only |

---

## Relation to sealed product story

| Sealed claim | Still true after C? |
|--------------|---------------------|
| Product = **`DIAMOND_BC3` Pass** | **Yes** — untouched |
| MoE default gap filler | **Still closed** |
| Concordant complementarity = non-product | **Yes** |
| MoE-only niche exists among composition-fail gaps | **Orthogonal**; C does not reopen Pass |

---

## Suggested reviewer reply line

> Accept `mixed_recovery` on primary `no_raw_alignment`. Workstream C closed for product decisions. Optional all-gap secondary only if we want strata for the dossier; otherwise proceed with overnight A/E and keep MoE complementarity non-Pass.

---

*End of results summary.*
