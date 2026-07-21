# Workstream A — gap metric/label sensitivity (partial results for reviewer)

**Date:** 2026-07-21  
**Role:** Coder summary after tipped P0 addendum (B1–B5)  
**Tip:** `team_reviews/2026-07-21_phase2_next_arms_prereg_addendum.md` (`Tip: AW`)  
**LRC job:** `24181133` (`p0a_gap_metric_sens`)  
**Artifacts:** `team_reviews/artifacts/gap_metric_sensitivity.json` / `.md`  
**Code:** `phase0/p0a/63_gap_metric_label_sensitivity.py` (branch `retrieval-based-pipeline-awang`)

---

## Verdict (honest)

**Partial A complete. Family arm blocked. Sealed MoE-gap Fail is not formally “strengthened,” but is replicated under all three completed locked definitions.**

| Locked def | Status | MoE vs BC3 (54 CI rule) |
|------------|--------|-------------------------|
| `broad_mv_k10` | ok | **does not beat** (Δ≈−0.126, CI entirely &lt;0) |
| `hit_at_10` | ok | **does not beat** (Δ≈−0.105, CI entirely &lt;0) |
| `precision_at_10_ge_0.5` | ok | **does not beat** (Δ≈−0.172, CI entirely &lt;0) |
| `family_mv_k10` | **incomplete** | not evaluable |

- Run `status=incomplete`; `strengthen_sealed_fail_allowed=False` (per tip B4).  
- **Do not** claim “robust under all tipped definitions.”  
- **Do** report: under every **completed** mandatory supporting def, MoE **does not beat** BC3 on sealed confirmation gaps (n=21420).  
- No MoE product Pass from A. No entropy GPU / D1 / panel growth.

---

## Numbers (confirmation gaps)

**`broad_mv_k10`** (replicates sealed gate):

- rates: MoE 0.389 vs BC3 0.508  
- counts: both 6792 / moe_only 1545 / comp_only 4081 / neither 9002  
- genome-mean Δ ≈ −0.126; CI [−0.136, −0.117]

**`hit_at_10`** (broad columns):

- rates: MoE 0.678 vs BC3 0.781  
- counts: both 13091 / moe_only 1422 / comp_only 3628 / neither 3279

**`precision_at_10_ge_0.5`** (broad):

- rates: MoE 0.267 vs BC3 0.433  
- counts: both 4321 / moe_only 1403 / comp_only 4958 / neither 10738

**Rescue-set Jaccard vs `broad_mv_k10` MoE-only:**

- vs `hit_at_10`: **0.075** → broad-conditional niche language  
- vs `precision_at_10_ge_0.5`: **0.420** → broad-conditional (below 0.5 threshold)  
- vs family: n/a (empty)

---

## Why family is incomplete (blocker for mode b)

LRC diagnosis (`64_diagnose_gap_family_labels.py`):

| Check | Result |
|-------|--------|
| Atlas ∩ Phase2 metadata | 127712 / 127712 OK |
| Gap IDs ∩ metadata | 21424 / 21424 OK |
| `primary_family_label` filled on Phase2 metadata | **0** |
| `pfam_ids` nonempty on Phase2 metadata | **0** |
| Phase1 `family_labels_hmmer.tsv` ∩ Phase2 | **0** (wrong ID space) |

Family retrieval job `24179707` failed in ~12s with empty family-labeled atlas/queries.  
**Mode (a)** (`family_mv_k10_on_broad_neighbors`) is also blocked for the same reason (needs family labels on neighbors).  
**Not tipped** to skip family or to substitute mode (a).

**To complete A later:** produce Phase2 family labels (e.g. HMMER / Pfam on `cds_phase2`), then re-run  
`submit/p0a/run_gap_family_retrieval_confirm.sh` → `run_gap_metric_sensitivity.sh`.

---

## Claim language for closeout packaging

Suggested wording:

> On the sealed confirmation DIAMOND-gap set (n=21420), MoE does not beat amino-acid composition under broad majority-vote @k=10, broad hit@10, or broad precision@10≥0.5 (genome-clustered 95% CIs entirely below zero in each case). Family-label sensitivity remains incomplete because Phase2 CDS lack family/Pfam labels joinable to the gap panel. Prior MoE-only niche enrichments should be treated as broad-definition–conditional (low Jaccard of MoE-only sets vs hit@10 / precision@10). Workstream A does not authorize a MoE product Pass. Next: seal `DIAMOND_BC3` (Workstream B).

---

## Next (ordered)

1. Sync these artifacts to Dori/GitHub (this note + `gap_metric_sensitivity.*` + optional job log).  
2. Reviewer: accept partial A narrative vs require Phase2 family labels before any “all-def” language.  
3. Coder: Workstream B — seal literal `DIAMOND_BC3` prec–cov + calibration (no MoE reopen).  
4. Parallel hygiene: Phase2 family-label pipeline when prioritized.

**Forbidden (unchanged):** entropy GPU, length D1, panel expansion, metric cherry-picking / MoE Pass from A.
