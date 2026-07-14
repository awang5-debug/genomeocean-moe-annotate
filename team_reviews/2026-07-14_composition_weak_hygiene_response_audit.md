# Hygiene response audit — Composition-weak LRC (2026-07-14)

**Date:** 2026-07-14  
**Audience:** Coder (patch before treating rebuild/hygiene as closed)  
**Reviewer:** Independent codebase + design audit  
**Coder response:** `team_reviews/2026-07-14_composition_weak_lrc_results_review_response.md`  
**Parent review:** `team_reviews/2026-07-14_composition_weak_lrc_results_critical_review.md`  
**Results commit (LRC):** `8028b6e`  
**Code audited:** Uncommitted hygiene diffs on `retrieval-based-pipeline-awang` (Dori checkout)

**Scripts / paths checked:**

| Item | Path |
|------|------|
| Response | `team_reviews/2026-07-14_composition_weak_lrc_results_review_response.md` |
| Remote QC (new) | `phase0/p0a/35_remote_family_slice_qc.py` |
| Hygiene SLURM (new) | `submit/p0a/run_composition_weak_hygiene.sh` |
| Remote slice | `phase0/p0a/30_build_remote_family_slice.py` |
| Decision / summary | `34_composition_weak_decision.py`, `33_composition_weak_eval_summary.py` |
| Calibrator / annotator | `13_calibrate_annotator.py`, `12_annotate_queries.py`, `28_annotator_phase1c_report.py` |
| Submit | `run_annotate_moe_v2.sh`, `run_composition_weak_ac.sh` |
| Tests | `phase0/tests/test_composition_weak_slices.py` |

---

## Executive summary

Coder **stance is good** (accepts A/C Fail; implements review hygiene; does not reopen P0-B). New QC / calibrator / HMMER annotator wiring is **mostly solid**. Ship after fixing a few sharp edges (AC vs rebuild flags, B regime name lock, rebuild job resources, pytest). Hygiene does **not** change the scientific dataset; it closes reporting bugs. Do **not** claim a new MoE win without reading `remote_family_slice_qc.md` and any rebuilt paired summary.

---

## Verdict table

| Area | Assessment |
|------|------------|
| Response stance vs science | **Good** — matches evidence |
| New scripts (`35_*`, hygiene) | **Mostly solid**; nits below |
| Calibrator / annotator HMMER fix | **Correct root-cause + good direction** |
| Design / dataset | Unchanged (20 genomes; A/C still mild BC3 stress); hygiene does not invent a new corpus |
| Bug severity | **No show-stopper**; fix edges before treating rebuilt A as confirmatory |

---

## What looks correct

1. **Remote QC (`35_remote_family_slice_qc.py`)** — Zero-id fraction, histogram, `id_source` counts, OK/Flag thresholds; writes `.md` + `.json`. Names match what `33_*` attaches (`remote_family_slice_qc`).

2. **`30` slice upgrades** — `n_m8_same_family_hits`, `id_source` ∈ `{observed, default_zero}`, `--require-observed-pident`, default `--max-seqs 1000`, provenance fields. `require_observed` logic is right; unit tests cover observed vs empty-m8.

3. **L3 / empty GFF diagnosis** — Matches panel fact (GFF Pfam empty). Defaulting `12` + `run_annotate_moe_v2.sh` to `family_labels_hmmer.tsv` with GFF fallback is correct. `_l3_diagnostics` marks L3 “not successfully evaluated” when `true_family_label` is empty — good.

4. **Calibration `fit_status`** — `ok` / `failed_target` / `failed_coverage` / `failed_no_data`; `chosen_threshold=null` on hard fail; `deploy_threshold` for annotator; schema `0.2`. Loader prefers `deploy_threshold`, else rejects failed fits → `0.72`. Spot-checked with project Python: OK.

5. **Decision wording (`34`)** — Distinguishes “Fail on finished A±C; B incomplete” vs “all regimes Fail including fragments.” Aligns with the parent review.

6. **Hygiene job** — QC → optional rebuild+reeval A → re-annotate with HMMER → Phase 1C → refresh decision. Invokes annotate via `bash` (SBATCH headers ignored) — OK.

---

## Bugs / sharp edges to fix

### 1. AC still allows default-zero unless `REBUILD_REMOTE=1`

`run_composition_weak_ac.sh` sets `--max-seqs 1000` but **not** `--require-observed-pident`. A fresh AC run can still admit `id_source=default_zero`.

**Coder action:** State in `remote_family_slice_qc.md` that AC-without-rebuild is **descriptive QC**; confirmatory cleaner slice needs hygiene `REBUILD_REMOTE=1` (or AC with `--require-observed-pident`).

### 2. Regime name drift for B

Decision `ORDER` / JSON names use `short_fragment_900` / `short_fragment_600`. Final Plan / schemas often say `short_fragment_900bp`.

**Coder action:** When B eval lands, `--regime` and summary filenames **must** match `34` (`short_fragment_900_eval_summary.json`, etc.) or decision keeps B as “missing.”

### 3. `REBUILD_REMOTE=1` may exceed hygiene SLURM envelope

Hygiene: 4 CPUs, 1.5 h, then full MMseqs easy-search + kNN. Timeout risk.

**Coder action:** Longer time / more CPUs when rebuild is on, **or** document rebuild as a separate longer job.

### 4. Stale m8 cache only via `--pident-m8`

Default path always re-searches when `--pident-m8` is unset (`if args.pident_m8 is None or not m8.is_file()`). Safe for max-seqs bumps.

**Coder action:** One-line note in `30` docstring / hygiene script so nobody assumes silent work-dir cache without the flag.

### 5. Tests need pytest

New default-zero assertions in `test_composition_weak_slices.py` look correct; Dori spot-check lacked pytest (`ModuleNotFoundError`).

**Coder action:** Run tests in the env that has pytest before merge.

### 6. Minor — `failed_coverage` still deploys precision-meeting threshold

Via `deploy_threshold=best_t`. Honest if JSON says `failed_coverage`; Phase 1C sweep remains the real OP check. Document in calibrator notes if not already clear.

---

## Naming / reference checklist

| Name | Status |
|------|--------|
| `35_remote_family_slice_qc.py` ↔ hygiene / AC / `33` attach | Consistent |
| `id_source` / `n_m8_same_family_hits` ↔ QC + tests | Consistent |
| `fit_status` / `deploy_threshold` ↔ `12` loader / `28` banner | Consistent |
| `family_labels_hmmer.tsv` primary | Consistent with Phase 1 family eval |
| Response → `..._lrc_results_critical_review.md` | Matches |
| `short_fragment_*` vs `*_bp` | **Watch for B** |

---

## Design / dataset (unchanged science)

Hygiene does **not** change the dataset story: same **20 genomes**, same `leave_genus` · `hard`, Regime A still ≤40% same-family AA id (**mild** BC3 stress), Regime C still hypo+HMMER (**product** stress, not composition knockout). Appropriate for post-hoc QC.

It does **not** repair MoE ≪ BC3 on A/C unless QC shows a large zero-id pile **and** a rebuild flips the paired CI (unlikely given ≈−15 / −21 pp gaps).

**Still incomplete:** Regime B (true composition handicap). Response correctly keeps that separate.

---

## Action items for the coder (checklist)

1. Clarify AC vs `REBUILD_REMOTE` / `--require-observed-pident` in QC text.  
2. Lock B regime string names to `34`’s `short_fragment_{600,900}`.  
3. Size rebuild job (or split) so MMseqs + retrieval finish.  
4. Docstring note on `--pident-m8` reuse behavior.  
5. Run `phase0/tests/test_composition_weak_slices.py` where pytest exists.  
6. After hygiene on LRC: paste `remote_family_slice_qc.md` zero-id fraction; only re-claim A if rebuilt paired metrics change.  
7. Do **not** reopen full-pool F7 vs BC3 or P0-B from hygiene alone.

---

## Bottom line

| Question | Answer |
|----------|--------|
| Response stance | **Accept** |
| Patches | **Ship after** nits above |
| Invented bad data? | **No evidence** |
| New MoE win? | **No** — hygiene closes review gaps; science Fail on A/C stands until (optional) cleaner rebuild says otherwise |

Point science lead at QC + any rebuilt `remote_family_eval_summary.md` before updating the Phase 1B decision narrative.
