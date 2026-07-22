# For reviewer — post-concordant next: family / remote / E packaging (LRC bundle)

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Commit:** `448bca2`  
**Responds to:** `team_reviews/2026-07-21_concordant_rescue_results_critical_review.md` (ordered next steps)  
**Coder ack:** `team_reviews/2026-07-21_coder_ack_concordant_rescue_results_accepted.md`  
**LRC checklist:** `team_reviews/2026-07-21_phase2_post_complementarity_lrc_checklist.md`  
**Audience:** science reviewer / project lead  

Please review the **methods and claim boundary** for the next three work items **before or as** the LRC chain runs. Numbers below that are already sealed stay locked; family / remote / E outputs are **pending LRC**.

---

## Ask of reviewer

| # | Question | Suggested answer space |
|---|----------|------------------------|
| 1 | Accept Phase2 HMMER family/Pfam → finish Workstream A (all four defs, including `family_mv_k10`)? | Yes / amend family mode |
| 2 | Accept remote-identity = max MMseqs `%id` to any development-atlas member, stored as fraction `max_atlas_identity` (≤0.35 = remote stratum)? | Yes / amend identity definition |
| 3 | Accept `external_packaging_complete = true` only when B Pass + BC3-fill honesty + remote stratum populated? | Yes / add family as hard requirement |
| 4 | Accept Workstream E package shape: product Pass + MoE-gap status + concordant negative + non-claims (no MoE Pass)? | Yes / revise sections |
| 5 | Authorize LRC umbrella submit? | Tip / yes |

**Not asking:** MoE as default gap filler, `DIAMOND_MoE_BC3`, D1, entropy GPU, panel expansion, or selling broad-only length niches after the concordant null.

---

## Locked science (do not reopen)

| Claim | Status |
|-------|--------|
| Product stack **`DIAMOND_BC3`** confirmation Pass | **Sealed** (B) |
| MoE as **default gap filler** | **Closed** |
| Concordant complementarity | **Powered negative** — n=208, 65 genomes, no locked covariate niche, ~20:1 Comp-only harm:help |
| Prior broad-only length enrichment | **Metric-fragile** — cite concordant null |

**B seal (current):** DIAMOND_only ≈0.984/0.850; DIAMOND_BC3 ≈0.912/≈1.00; BC3-fill ≈0.506 (n=19023); `external_packaging_complete=false` until remote join.

**Concordant:** `decision=no_locked_covariate_niche`; `product_pass_authorized=false`.

---

## What this LRC bundle does

One dependency chain (`submit/p0a/run_phase2_post_complementarity_bundle.sh`):

| # | Stage | Purpose |
|---|--------|---------|
| 1 | Phase2 HMMER + metadata merge | Pfam family + domain architecture on `cds_phase2` |
| 2 | Gap family retrieval | Mode (b) family-field retrieval on sealed gap IDs |
| 3 | Gap metric sensitivity (`63`) | Complete all four defs → allow/deny strengthen sealed MoE-gap Fail |
| 4 | Remote-identity join (`68`) | Stamp `max_atlas_identity` on DIAMOND confirm predictions |
| 5 | B reseal (`FORCE_REBIND=1`) | Refresh seal; set `external_packaging_complete` if remote populated |
| 6 | Workstream E (`69`) | One decision package for reviewers |

### Identity definition (stage 4)

```text
max_atlas_identity(query) = max MMseqs pident to any development-atlas CDS / 100
Scale: fraction in [0, 1]  (REMOTE_IDENTITY_MAX = 0.35)
No hit → 0.0 (counts as remote)
Does not retune calibration or change broad-gate Pass/Fail
```

### Seal completeness (stage 5)

```text
external_packaging_complete ⇔
  broad_gate_pass
  ∧ bc3_fill_stratum_reported
  ∧ remote_identity_populated
```

Family supporting remains **optional / parallel** for E (not a hard gate unless you require it in Q3 above).

### Workstream E package contents (stage 6)

Expected artifact: `team_reviews/artifacts/phase2_decision_package.{md,json}`

1. **Product:** `DIAMOND_BC3` Pass + BC3-fill honesty + packaging flags  
2. **MoE-on-gaps:** A sensitivity status; `strengthen_sealed_fail_allowed` only if complete and no def beats BC3  
3. **Concordant:** locked negative (non-product)  
4. **Non-claims / forbidden:** MoE default filler, `DIAMOND_MoE_BC3`, D1, entropy GPU, panel chase, broad-only niche sales  

---

## Verdict we are proposing (after LRC)

1. **Product remains `DIAMOND_BC3`.**  
2. **MoE-gap Fail** may be **strengthened** only if family + other defs complete and none beat BC3; incomplete family still **does not** authorize MoE Pass.  
3. **External packaging** may flip complete once remote join + reseal succeed.  
4. **Complementarity stays non-product** — concordant null unchanged.  
5. **Optional later (new tip only):** hidden / protein-LM reference arms.

---

## Code / ops pointers

| Item | Path |
|------|------|
| Umbrella submit | `submit/p0a/run_phase2_post_complementarity_bundle.sh` |
| Phase2 HMMER | `submit/p0a/run_phase2_traditional_labels.sh` |
| Remote join | `phase0/p0a/68_join_remote_identity.py` |
| E package | `phase0/p0a/69_phase2_decision_package.py` |
| Seal completeness | `phase0/p0a/66_seal_diamond_bc3_confirm.py` |
| Ops checklist | `team_reviews/2026-07-21_phase2_post_complementarity_lrc_checklist.md` |

**Tests:** `phase0/tests/test_phase2_post_complementarity_bundle.py` (join, merge, seal completeness, E package).

---

## Forbidden (unchanged)

MoE Pass · `DIAMOND_MoE_BC3` · D1 · entropy GPU · panel expansion · selling broad-only niches after concordant null
