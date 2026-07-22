# Reviewer summary — Workstream B seal + Phase 2 product status

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Audience:** science reviewer / project lead  
**Seal artifacts:** `team_reviews/artifacts/phase2_diamond_bc3_confirm.{json,md}`  
**Seal code commit (LRC run):** `bda473e`  
**Artifact commit:** `2e74908`  
**LRC job:** `24187324` (`p0a_diamond_bc3_seal`)

---

## Verdict

**Accept Workstream B: confirmation Pass for product stack `DIAMOND_BC3`.**

On the sealed confirmation panel, selective DIAMOND + amino-acid composition (`BC3_aa`) on formal DIAMOND gaps meets the locked broad precision–coverage gate (prec ≥ 0.85 at cov ≥ 0.20). Side-by-side, `DIAMOND_only` also clears the gate; the stack’s value is near-full coverage with an expected precision trade.

**MoE-on-gaps remains CLOSED.** Partial Workstream A does not authorize a MoE product Pass. Entropy GPU / length D1 / panel expansion stay forbidden.

---

## What was tested (claim boundary)

| Item | Locked meaning |
|------|----------------|
| Method `DIAMOND_BC3` | Selective DIAMOND call when `abstain=0`; else `BC3_aa` on formal gaps; else abstain |
| Method `DIAMOND` / `DIAMOND_only` | Same selective DIAMOND without BC3 fill |
| Confirmatory endpoint | **Broad** precision–coverage |
| Calibration | Development-locked threshold bound on confirmation (no retune); SHA below |
| Family | Supporting only (empty here — Phase2 family labels still missing) |
| Remote-identity stratum | Supporting only (empty — DIAMOND rows lack `max_atlas_identity`; **not** a Fail) |
| MoE | Out of scope for this seal; gap Fail from prior confirmation stands |

This seal answers: *Is the MoE-closeout product slogan an artifact?* **Yes — Pass with SHA.**

---

## Results (confirmation)

### Power

| Check | Value |
|-------|------:|
| `power_status` | **powered** |
| Gap queries | 21,424 |
| Genomes with gap | 74 |
| Eligible confirmation queries | 126,688 |

### Broad precision–coverage (confirmatory)

| Method | Precision | Coverage | n_called / n_eligible |
|--------|----------:|---------:|----------------------:|
| `DIAMOND_only` | **0.984** | **0.850** | 107,661 / 126,688 |
| `DIAMOND_BC3` | **0.912** | **1.000** | 126,684 / 126,688 |

| Contrast | Value |
|----------|------:|
| Coverage lift (BC3 − only) | **+0.150** |
| Precision Δ (BC3 − only) | **−0.072** |
| Locked targets | prec ≥ **0.85**, cov ≥ **0.20** |

Both stacks **Pass**. Decision package recommends **`DIAMOND_BC3`** (higher coverage at still-above-target precision).

### Stitch accounting

| Source | Count |
|--------|------:|
| DIAMOND selective calls kept | 107,661 |
| BC3 fills on gaps | 19,023 |
| Stack abstain | 4 |
| Gaps missing BC3 | 4 |

Policy string: *DIAMOND selective call when abstain=0; else BC3_aa on gap; else abstain.*

### Calibration / provenance

| Field | Value |
|-------|-------|
| `calibration_sha256` | `365aa510fbbc58a7e7edc9ed2ad52d597eee37ee16a445a6debbfae6d402fbf0` |
| Locked threshold | 0.333333 |
| Decision | `status=pass`, `product_recommendation=DIAMOND_BC3` |
| `moe_arm_authorized` | **False** |

---

## Rationale

1. **Product path was assumed after MoE gap Fail.** Closing MoE-on-gaps without a sealed `DIAMOND_BC3` package left the default stack as a slogan. B makes it an artifact with calibration binding and confirmation power floors met.

2. **Precision–coverage trade is expected and acceptable under the gate.** Filling ~19k gaps with composition drops precision (~0.984 → ~0.912) while lifting coverage (~0.85 → ~1.00). Both remain above targets; the stack is the coverage-complete annotator, not a precision maximizer.

3. **`DIAMOND_only` already Passes.** The stack is not required to “rescue” a failing DIAMOND; it is the preferred product recommendation when full coverage is desired. Reviewer may still cite `DIAMOND_only` as a high-precision selective option.

4. **MoE does not enter the stack.** Prior confirmation: MoE trails BC3 on formal gaps (~39% vs ~51% broad correct). Partial A replicated that under broad MV, hit@10, and precision@10≥0.5 (family incomplete). Niche enrichments remain **broad-definition–conditional** (MoE-only Jaccard vs hit@10 ≈ 0.075).

5. **Supporting tables empty ≠ Fail.** Family and remote-identity blocks are null for known hygiene reasons (no Phase2 family/Pfam labels; no `max_atlas_identity` on DIAMOND prediction rows). Confirmatory Pass does not depend on them.

---

## Conclusions (lockable language)

Suggested closeout wording:

> On the sealed Phase 2 confirmation panel, the product stack **DIAMOND selective → BC3 on formal gaps (`DIAMOND_BC3`)** meets the preregistered broad precision–coverage gate (precision ≈ 0.912, coverage ≈ 1.00; targets 0.85 / 0.20) with development calibration bound (`calibration_sha256` as in `team_reviews/artifacts/phase2_diamond_bc3_confirm.json`). Relative to selective DIAMOND alone (precision ≈ 0.984, coverage ≈ 0.850), the stack trades ~7 pp precision for ~15 pp coverage. MoE-on-gaps remains closed: MoE does not beat composition on confirmation gaps under completed Workstream A definitions, and this seal does not reopen a MoE product arm. Family-label and remote-identity metrics are supporting and currently unavailable pending Phase2 labeling / identity joins.

---

## Prior context (Workstream A, partial — unchanged)

| Def | MoE vs BC3 on sealed gaps |
|-----|---------------------------|
| `broad_mv_k10` | Does **not** beat (Δ≈−0.126) |
| `hit_at_10` | Does **not** beat (Δ≈−0.105) |
| `precision_at_10_ge_0.5` | Does **not** beat (Δ≈−0.172) |
| `family_mv_k10` | **Incomplete** (no Phase2 family/Pfam labels) |

Do **not** say “Fail strengthened under all tipped defs” until family completes. Do **not** claim MoE product Pass from niches.

Detail: `team_reviews/2026-07-21_workstream_a_partial_results_for_reviewer.md`  
Artifacts: `team_reviews/artifacts/gap_metric_sensitivity.*`

---

## Next steps (ordered)

| Priority | Action | Notes |
|----------|--------|-------|
| 1 | **Reviewer accept B Pass / `DIAMOND_BC3`** | Or request remote-identity join / family supporting before packaging |
| 2 | **Methods / negative-result packaging (Workstream E)** | Metric defs, MoE help/harm, A partial + B Pass, explicit non-claims |
| 3 | **Parallel: Phase2 family/Pfam labels** | Then family retrieval → re-run `63` → only then “all four defs” language |
| 4 | **Optional later: Workstream C (GO hidden)** | Only if science lead tips; not authorized by B |
| 5 | **Optional later: protein-LM reference (D)** | External ceiling; non-product |

### Forbidden (unchanged)

- Entropy-weighted GPU re-extract  
- Length D1 policy tip without new tip  
- Panel expansion to chase MoE  
- MoE Pass from A or from niche enrichments  
- Treating incomplete A as “all-def Fail strengthened”  
- Reopening MoE-on-gaps inside `DIAMOND_BC3`

---

## Artifact index

| File | Role |
|------|------|
| `team_reviews/artifacts/phase2_diamond_bc3_confirm.json` | Full B seal (numbers + SHAs) |
| `team_reviews/artifacts/phase2_diamond_bc3_confirm.md` | Human seal summary |
| `team_reviews/2026-07-21_workstream_b_diamond_bc3_seal_checklist.md` | Run checklist |
| `phase0/p0a/65_stitch_diamond_bc3.py` | Stitch |
| `phase0/p0a/66_seal_diamond_bc3_confirm.py` | Package |
| `submit/p0a/run_diamond_bc3_confirm_seal.sh` | LRC one-shot |

---

## One-line status for science lead

> Workstream B sealed on confirmation: **Pass → `DIAMOND_BC3`** (prec 0.912 / cov ~1.00 vs DIAMOND_only 0.984 / 0.850); MoE stays closed; family labels remain parallel hygiene.
