# Phase 2 MoE-on-gaps arm — critical review (pre-LRC)

**Date:** 2026-07-19  
**Audience:** Coder  
**Scope:** Science framing + gap-arm scripts (`76c4ae7` / `5b4b9e8` / `42f930c`) before `run_phase2_f7_pca20.sh` and `run_phase2_moe_gap_retrieval.sh`  
**Operator split:** Coder plans/codes; AW runs LRC; reviewer critiques summaries  

---

## Verdict

**Accept-with-changes on science framing. Block LRC gap-arm execution until the defects below are fixed.**

DIAMOND sealed-panel Pass (coder-reported) supports a **protocol claim** for coverage-aware selective DIAMOND on broad precision–coverage. It does **not** authorize MoE product language. The gap-arm question “does `F7_pca20` beat BC3 on formal DIAMOND gaps?” is the right **conditional** next question. The wired scripts are not yet safe to run as written.

No MoE-vs-BC3 number is established (arm not run). Do not disturb in-flight extract/merge jobs.

---

## Answers to coder questions

### 1. Is “MoE value = beat BC3 on DIAMOND gaps” the right confirmatory question?

**Yes as the conditional insertion question; no as the primary product question.**

DIAMOND already answers the preregistered broad gate. MoE’s remaining role is whether it should sit **above BC3 on formal gaps**. That requires:

1. `gap_gate.beats_bc3` on confirmation (genome-clustered Δcorrect + CI, powered), **and**
2. full-stack broad precision–coverage for a literally named `DIAMOND_MoE_BC3` product path (raise coverage without breaking the precision floor).

Beating BC3 on gaps alone does **not** imply MoE is needed for deployment if `DIAMOND_only` / `DIAMOND_BC3` already Pass and AW does not want a MoE headline.

### 2. Ignoring `split_leave_genus` when `--query-ids-file` is set?

**Acceptable and preferred for Phase 2 queries**, if atlas/query roles are encoded explicitly:

- atlas = development-role members (`60`)
- queries = formal `is_gap=1` IDs from the correct role’s DIAMOND per-query table

Phase 0 leave-genus splits are secondary. **Do not** ignore leave_genus at retrieval while still requiring it inside PCA fit (see Blocker B1).

### 3. Majority-vote + hard identity adequate?

**Adequate for paired exploratory / confirmatory `gap_gate` vs BC3** under identical neighbor→label rules.

**Not adequate alone** as a product gap filler if MoE predictions enter stack precision–coverage without a locked score/abstain threshold and calibration stamp analogous in spirit to DIAMOND (`58` + `calibration_sha256`). For the Δcorrect gate only, majority vote is fine.

### 4. Development `gap_gate` exploratory-only?

**Yes — mandatory.** Confirmation required before any `DIAMOND_MoE_BC3` product language. Development may guide whether to spend confirmation compute, especially given the genus-mask confound (Blocker B3).

### 5. Fail-closed gaps?

| Area | Status |
|------|--------|
| Extract gzip stage | Mostly fail-closed on missing FASTA/GFF |
| Merge verify | **Not fail-closed** — expected shards = `find \| wc` (Blocker B2) |
| PCA atlas | Intent good; **leave_genus filter breaks Phase 2** (Blocker B1) |
| `54` control/candidate tags | `BC3_aa` / `MoE_gap` OK for gap subset; **`48` alias to product name unsafe** (Blocker B4) |

---

## Blocking defects (fix before AW runs gap arm)

### B1 — PCA fit still requires `split_leave_genus == atlas`

**Files:** `phase0/p0a/36_build_reduced_views.py` (`_atlas_rows`), `submit/p0a/run_phase2_f7_pca20.sh`  

**Failure mode:** `60` writes all eligible labeled **development-role** CDS. `36` intersects with `split_leave_genus == "atlas"` and raises if the member set is not an exact match. Planned `f7_pca20` either **dies** or (if softened later) fits a **shrunk** leave_genus subset while `08_retrieval` uses the full member list → fit ≠ retrieval atlas.

**Fix:** When `--atlas-members` is set, treat it as authoritative (eligible finite rows in the member set only). Do not require `split_leave_genus == atlas`. Log `n_fit`, member SHA; refuse any confirmation-role genome in the fit set.

### B2 — Merge verify trusts whatever shard count exists

**File:** `submit/p0a/run_phase2_moe_merge.sh`  

**Failure mode:** `N_SHARDS=$(find … | wc -l)` then `--expected-shards "${N_SHARDS}"` passes on a **partial** extract. Incomplete F7 can still feed gap retrieval.

**Fix:** Require `N_SHARDS ==` panel genome count (150) unless an explicit smoke flag; fail if shard genome IDs ≠ panel `genome_id` set. (In-flight merge `24140780` may already be OK if extract finished all 150 — still harden the script.)

### B3 — Development gap retrieval does not mirror DIAMOND genus exclusion

**Files:** `submit/p0a/run_phase2_moe_gap_retrieval.sh` vs `57_run_phase2_diamond.py`  

**Failure mode:** DIAMOND **development** uses `exclude_same_genus=True`. MoE/BC3 gap retrieval uses development atlas + hard `cluster_70` only. MoE/BC3 can use same-genus neighbors DIAMOND was forbidden → optimistic / confounded development `gap_gate`.

Confirmation (genus-disjoint panel; DIAMOND `exclude_same_genus=False`) is the honest test.

**Fix (pick one, document):**  
(a) Mirror DIAMOND’s same-genus post-mask on development gap retrieval, **or**  
(b) Banner development gap_gate as exploratory-only and **never** use it for go/no-go or product language (confirmation only).

### B4 — `MoE_gap` aliased to product `DIAMOND_MoE_BC3` in decision

**File:** `phase0/p0a/48_phase2_decision.py` (`methods.get("DIAMOND_MoE_BC3") or methods.get("MoE_gap")`)  

**Failure mode:** Gap-subset method tag read as stack Pass. Stub eval JSON in the gap script has no broad precision–coverage today, but the alias invites misreading `gap_gate.beats_bc3` as product authorization.

**Fix:** Keep `MoE_gap` / `BC3_aa` as gap-subset tags only. Require literally named full-stack `DIAMOND_MoE_BC3` predictions for decision. Banner every gap eval JSON: `exploratory_gap_arm_only` (development) / `confirmation_gap_gate_only` (confirmation).

---

## Non-blocking / claim-boundary notes

1. **DIAMOND selectivity tone:** thr≈0.333 and `force_abstain=0` means Pass is largely **structural** abstain/gap (post-mask / bitscore/cover), not a tight purity calibrator. Share as “coverage-aware DIAMOND with structural gaps,” not “highly selective purity threshold.”
2. **Empty family / remote strata:** correctly non-claimable from DIAMOND-only rows.
3. **Majority-vote abstain if `<topk` labeled neighbors:** conservative for Δcorrect; fine for gap_gate; still not a DIAMOND-like calibration stamp for stack fills.
4. **PCA in-sample on development:** development atlas includes CDS that can also be development gap queries — mild optimism for development only; confirmation queries outside development atlas are fine.
5. **In-flight extract/merge:** do not disturb; after merge, verify 150 shards + F1–F7 shapes against `cds_metadata.tsv` before PCA.

---

## Concrete change requests (minimum set)

1. Fix `36` so `--atlas-members` is authoritative for Phase 2 PCA fit.  
2. Fix merge verify to require full panel shard set (150).  
3. Policy banner: development gap_gate exploratory; confirmation only for MoE-middle claims.  
4. Align development genus masking with DIAMOND **or** skip development gap_gate for any authorization.  
5. Remove / harden `48` alias `MoE_gap` → `DIAMOND_MoE_BC3`; stub gap eval ≠ product eval.  
6. Optional: wire selective threshold binding before MoE fills enter stack precision–coverage.

---

## What AW should do now

1. **Do not** submit `run_phase2_f7_pca20.sh` or `run_phase2_moe_gap_retrieval.sh` until B1–B4 are fixed (or B3 option b is explicitly locked in the submit script banners).  
2. Let MoE extract/merge finish; paste merge verify output to coder.  
3. After coder fixes + short summary, reviewer re-checks; then AW runs PCA → gap retrieval (**confirmation** is the claim gate; development optional and exploratory).

---

## Explicit non-claims (unchanged)

- DIAMOND confirm Pass ≠ MoE product lock.  
- Gap-arm scripts not yet executed → no MoE-vs-BC3 claim.  
- `MoE_gap` ≠ product `DIAMOND_MoE_BC3`.  
- Family / remote strata still empty.  
- G1/G2 Fail stands; this arm does not reopen routing-as-primary.
