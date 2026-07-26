# Phase 2 finished-scaffold review (post-fix)

**Date:** 2026-07-17  
**Audience:** Coder / science lead  
**Prior review:** `team_reviews/2026-07-17_phase2_scaffold_critical_review.md`  
**Tests:** `pytest phase0/tests/test_phase2_coverage_annotator.py` → **11 passed**; shell scripts `bash -n` OK

## Verdict

**Accept with minor follow-ups.** The five blocking defects from the earlier scaffold review are fixed. The codebase is now a **defensible Phase 2 gate/scaffold**, ready for hygiene → win/harm → panel freeze. It is still **not** an end-to-end annotator: DIAMOND/hidden extraction and `gap_gate` writers remain stubs.

---

## Blocking items from prior review — status

| ID | Issue | Status |
|----|-------|--------|
| B1 | Decision Pass for MoE/GO without gap-vs-BC3 | **Fixed** — `gap_arm_ok()` requires `gap_gate.beats_bc3` (+ optional CI/n checks) for `GAP_ARM_OUTCOMES` |
| B2 | Missing bitscore → all queries are gaps | **Fixed** — `is_gap` raises if bitscore/cover fields missing when those clauses apply; calibration fails closed |
| B3 | Evaluate ignores locked threshold | **Fixed** — requires `calibration_sha256` + `threshold_applied` on every prediction row |
| B4 | Niche floors were magic numbers | **Fixed** — `MIN_GENOMES_WITH_MULTI_METRIC_MOE`, `MIN_MULTI_METRIC_MOE_WINS` in config + prereg |
| B5 | Soft provenance | **Fixed** — missing commit/panel fields fail when G1 JSON expects them |

Also addressed: max-target-seq saturation class in `45`; `53_lock_moe_gap_view.py`; G2 wording in both `.md` and `.json`; prereg updated for calibration binding and niche floors.

---

## Remaining issues (non-blocking for hygiene/win-harm; blocking for product Pass)

### R1. No writer produces `gap_gate` on confirmation JSON

`47_evaluate_phase2_annotator.py` never computes MoE/GO vs BC3 on the gap subset. Decision correctly **fail-closes** without `gap_gate`, so MoE/GO cannot Pass accidentally — but they also **cannot Pass at all** until a script attaches:

```json
"gap_gate": {"beats_bc3": true, "ci_lo": ..., "n_gap": ..., "n_genomes": ...}
```

**Needed before confirmation:** a small gap-comparison stage (or extension of 47) that builds genome-clustered Δ on DIAMOND-gap queries only and writes `gap_gate` under each gap-arm method.

### R2. Heavy stages still stubs

Submit script still only notes that `moe-gap-*` / DIAMOND / hidden / protein-LM prediction TSVs must be supplied via env. No GPU extraction, DIAMOND blastp, or stack assembler is implemented.

**Say to stakeholders:** gates and win/harm are ready; representation extraction is next work package.

### R3. `53_lock_moe_gap_view.py` can lock with `--view` alone

If `--win-harm-json` is absent, `--view F7` still writes a lock (`science_lead_tip_present: null`). That bypasses the tip gate.

**Fix:** refuse locking without a tipped audit JSON unless a dated `--override-reason` is required; never allow bare `--view` in submit paths.

### R4. `gap_arm_ok` allows `beats_bc3=True` with `ci_lo` omitted

Optional CI is fine for incomplete drafts, but confirmatory Pass should require `ci_lo > 0` (and power floors) when `role=confirmation`. Prefer fail-closed for confirmation.

### R5. Case studies still lack neighbor/alignment join

`50` samples winners; neighbor export exists in `08` but is not wired. Keep labeled as stub.

### R6. `index_per_query` label filter still awkward

Works for current G1 files; simplify when touching 49 again.

### R7. Submit does not call `53`

After tipped win/harm, document/run `53` before `moe-gap-*`. Optional stage `lock-moe-view` would help.

---

## What you can run now (recommended order)

1. **Hygiene (LRC):** `51_phase1c_artifact_manifest.py --lrc-repo … --copy-missing` until `audit_ready=true`.
2. **Win/harm:** `49` (+ optional `50`); science-lead tip before any MoE-before-BC3 addendum.
3. **Panel:** freeze candidates with `44` (genus-disjoint 75/75).
4. **Do not** run confirmation decision expecting MoE/GO Pass until R1 exists.

---

## Tests

Current suite covers the fixed blockers (gap_gate refusal, missing bitscore, calibration binding, hard provenance, niche thresholds). Still missing dedicated tests for:
- `53` refusing `--view` without tipped audit
- confirmation requiring `ci_lo > 0` on gap arms
- end-to-end gap_gate writer (once implemented)

---

## Bottom line

Coder finished the scaffold **correctly relative to the prior blocking review**. Safe next science step is **Phase 1C artifact restore → MoE win/harm audit**. Product confirmation of DIAMOND→MoE/GO stacks remains blocked until gap-gate metrics are computed and heavy prediction stages exist — by design of the fail-closed decision logic.
