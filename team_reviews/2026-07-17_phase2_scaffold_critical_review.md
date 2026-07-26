# Phase 2 scaffold critical review (pre-implementation finish)

**Date:** 2026-07-17  
**Audience:** Coder  
**Scope:** Uncommitted Phase 2 / win-harm scaffolding on `retrieval-based-pipeline-awang`  
**Tests run:** `pytest phase0/tests/test_phase2_coverage_annotator.py` → **11 passed**; shell `bash -n` OK on submit/smoke scripts

## Overall verdict

**Accept as scaffolding with required defect fixes before claiming Phase 2 is runnable.**

What landed is directionally correct and matches the amended plan:
- broad confirmatory gate + family supporting
- 75/75 panel builder with no Pfam-driven selection
- win/harm audit as confirmation-arm gate only
- MoE tip gate for `DIAMOND_MoE_BC3`
- power floors → underpowered
- protein-LM locked as non-gate reference
- G2 decision wording corrected

It is **not** yet a complete annotator pipeline. Several scientific and contract defects can produce wrong product recommendations or silent bad gap sets.

---

## What is good

1. `phase0/lib/phase2_annotator_config.py` centralizes endpoints, power floors, MoE candidates, protein-LM id, and product outcomes including `DIAMOND_MoE_BC3`.
2. Preregistration records science tip, atlas/query roles, and audit≠product lock.
3. `49_moe_win_harm_audit.py` has the right banner, contingency tables, multi-metric rule, per-genome breakdown, and “confirmation arm not product lock” language.
4. `48_phase2_decision.py` correctly refuses MoE-before-BC3 without tip when `--require-moe-arm-tip` is set; underpowered ≠ Fail.
5. `51_phase1c_artifact_manifest.py` blocks silent audits when required TSVs are missing.
6. `08_retrieval.py --export-topk-neighbors` is opt-in and non-breaking.
7. Submit script stages `moe-gap-*` behind tip + `confirmation_arm=DIAMOND_MoE_BC3`.
8. Focused tests cover genus disjointness, tip gate, power floors, multi-metric rule, and audit_ready.

---

## Blocking defects (fix before running real stages)

### B1. Decision can Pass `DIAMOND_*_GO_hidden` without the gap gate

`48_phase2_decision.decide()` picks the first stack whose **broad precision–coverage** meets the target. It does **not** check that GO-hidden (or MoE) beat BC3 on the formal gap subset with genome-clustered CI.

So a confirmation JSON can award `DIAMOND_BC3_GO_hidden` even if GO-hidden never beat BC3 on gaps.

**Fix:** For any outcome that includes MoE or GO-hidden, require an explicit sidecar field, e.g. `gap_gate: {beats_bc3: true, ci_lo>0, n_gap, n_genomes}`, and fail closed if missing. Broad precision–coverage alone is insufficient for gap arms.

### B2. Gap rule treats missing bitscore as 0 → everything is a gap

In `46_calibrate_selective_annotator.is_gap`, missing `top_bitscore`/`bitscore` defaults to `0.0`, and `0 < DEFAULT_MIN_BITSCORE (50)` marks the query as gap.

If DIAMOND diagnostics lack bitscore columns, **all queries become gaps**, calibrating and evaluating the wrong subset.

**Fix:** If bitscore/coverage fields are absent, fail fast or treat as “unknown” (do not apply that clause). Add a test where missing bitscore does not classify all rows as gaps.

### B3. Evaluate does not apply the locked calibration threshold

`47_evaluate_phase2_annotator.py` trusts whatever `abstain` flags are in the prediction TSV. It records `locked_threshold` but never applies it.

If upstream writers forget the threshold, confirmation metrics are not the locked policy.

**Fix:** Either (a) apply `fit.threshold` inside 47 when a score column is present, or (b) refuse to evaluate unless predictions carry `calibration_sha256` + `threshold_applied` matching the calibration file. Prefer (b) plus an assert in the submit script.

### B4. Win/harm niche thresholds are magic numbers outside config/prereg

`decide_confirmation_arm` hardcodes `n_genomes_with_multi_metric >= 2` and `multi_metric_moe_wins >= 50`.

These are scientific gates and must live in `phase2_annotator_config.py` + the Phase 2 preregistration before any audit outcome is inspected.

### B5. Provenance validation is too soft

`validate_provenance` skips checks when per-query rows lack `code_commit` / `panel_fingerprint_sha256` (`if expected_commit and commits and ...`).

Empty provenance currently passes.

**Fix:** If `--g1-json` supplies expected commit/panel, require those fields on scored rows and fail if missing or mismatched.

---

## Important non-blocking defects

### N1. Pipeline is scaffolding, not end-to-end

Submit stages `diamond-dev`, `diamond-confirm`, `hidden-dev`, `proteinlm-ref`, `hidden-confirm` are mentioned in comments but **not implemented**. `moe-gap-*` only prints a tip-gate OK message.

Do not tell science lead “Phase 2 is implemented.” Say “scaffold + gates ready; extraction/prediction writers still required.”

### N2. `45` does not flag DIAMOND max-target-seq saturation

G3 underfill diagnosis needs “raw hits hit the 1000 cap” vs “no more significant hits.” `classify_row` cannot see that. Add an optional `n_raw_hits >= max_target_seqs` class.

### N3. `index_per_query` label filter is hard to read / fragile

Simplify to: require `label_field` match when the column is present; if absent, only accept files known to be single-label (or require the column).

### N4. Case studies ignore neighbor exports

`50_moe_win_case_studies.py` samples joined rows but does not join `topk_neighbor_cds_ids` or compute AA identity. Fine as a stub; do not call it “case studies with alignments” until neighbor join + identity exist.

### N5. Decision priority prefers richer stacks automatically

Order is MoE → BC3+GO → BC3 → GO → DIAMOND-only. That is OK **only after** B1 gap gates. Without B1, richer names win incorrectly.

### N6. G2 wording fixed in `.md` only

`geometry_residual_decision.md` was updated; regenerate `.json` `interpretation` from `41_geometry_residual_decision.py` (or edit both) so sidecars match.

### N7. Panel builder assumes one genome per genus globally

Consistent with the locked confirmation design (atlas=all development; queries=sealed; no within-confirmation leave-genus). Document that development leave-genus CV cannot separate leave-genome vs leave-genus with this design—already acceptable per plan, but state it in the panel sidecar.

### N8. Win/harm can recommend a view without writing it into config

`locked_moe_view` is only in the audit JSON. `LOCKED_MOE_GAP_VIEW` in config stays `None` until someone sets `PHASE2_LOCKED_MOE_VIEW` / runs 52. Add an explicit `53_lock_moe_gap_view.py` (or extend 52) that refuses to lock without tipped audit JSON.

---

## Script-by-script checklist

| Script | Status | Action |
|--------|--------|--------|
| `phase2_annotator_config.py` | Good | Move niche thresholds here |
| `phase2_coverage_aware_preregistration.md` | Good | Tip still blank (expected) |
| `44_build_phase2_panel.py` | Good | Keep attrition post-hoc only |
| `45_diamond_coverage_diagnostics.py` | Thin | Add cap-saturation class |
| `46_calibrate_selective_annotator.py` | **Fix B2** | Fail on missing bitscore/cover fields when those clauses are enabled |
| `47_evaluate_phase2_annotator.py` | **Fix B3** | Bind threshold / calibration hash |
| `48_phase2_decision.py` | **Fix B1** | Gap-gate required for MoE/GO outcomes |
| `49_moe_win_harm_audit.py` | **Fix B4,B5** | Config thresholds + hard provenance |
| `50_moe_win_case_studies.py` | Stub OK | Later: neighbors + identity |
| `51_phase1c_artifact_manifest.py` | Good | Run on LRC with `--copy-missing` before win-harm |
| `52_lock_hidden_representation_arm.py` | Good | Spec lock only; extraction still pending |
| `08_retrieval.py` neighbor export | Good | Opt-in |
| `run_phase2_coverage_annotator.sh` | Partial | Document unimplemented heavy stages |
| Tests | 11 pass | Add tests for B1–B5 |

---

## Required tests to add

1. Missing bitscore columns → calibration/gap builder errors (not all-gap).
2. Decision without `gap_gate.beats_bc3` cannot return `DIAMOND_GO_hidden` / `DIAMOND_MoE_BC3`.
3. Evaluate refuses predictions that do not reference calibration hash/threshold.
4. Provenance: rows missing `code_commit` fail when g1-json expects one.
5. Niche thresholds read from config (change config → decision changes).

---

## Recommended coder order (next 1–2 days)

1. Fix B1–B5 + matching tests.
2. Run hygiene on LRC (`51` with `--lrc-repo` / `--copy-missing`) until `audit_ready=true`.
3. Run win-harm only; tip before any MoE-before-BC3 addendum.
4. Implement prediction writers / DIAMOND-dev jobs as separate stages—do not pretend evaluate/decision alone is the annotator.

---

## Bottom line for science lead

The coder delivered a **defensible scaffold** aligned with the Phase 2 plan and the MoE win/harm gate. It is **not yet scientifically safe to run confirmation decisions** until gap-gate checks, bitscore handling, calibration binding, and hard provenance are fixed. After those fixes, proceed with hygiene → win-harm → panel freeze.
