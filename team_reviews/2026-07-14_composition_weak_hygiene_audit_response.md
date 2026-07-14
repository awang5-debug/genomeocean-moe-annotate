# Hygiene audit response — Composition-weak (2026-07-14)

**Parent:** `team_reviews/2026-07-14_composition_weak_hygiene_response_audit.md`  
**Stance:** **Accept** all nits; patches below. Science unchanged (A/C Fail stands; no P0-B).

---

## Checklist

| # | Audit item | Action |
|---|------------|--------|
| 1 | AC vs `REBUILD_REMOTE` / `--require-observed-pident` | QC + AC headers state AC = **descriptive**; confirmatory = `run_composition_weak_rebuild_a.sh` |
| 2 | B regime name lock | Canonical `short_fragment_{600,900}` in prereg / `32` / `33`; `34` aliases `*_bp` |
| 3 | Rebuild SLURM envelope | Split: light hygiene (4c/1.5h) vs rebuild A (8c/8h/32G). `REBUILD_REMOTE=1` on hygiene now errors with pointer |
| 4 | `--pident-m8` reuse note | Docstring on `30`; rebuild script uses explicit `PIDENT_M8=` only |
| 5 | pytest | `phase0/tests/test_composition_weak_slices.py` — **5 passed** under project Python 3.11 |
| 6 | `failed_coverage` deploy | Calibrator notes document precision-meeting threshold + Phase 1C as real OP check |
| 7 | Do not reopen P0-B | Unchanged |

---

## Files touched

- `phase0/p0a/35_remote_family_slice_qc.py` — descriptive vs confirmatory wording + checklist
- `phase0/p0a/30_build_remote_family_slice.py` — `--pident-m8` no-silent-cache note
- `phase0/p0a/32_build_short_fragments.py`, `33_*`, prereg — B name lock
- `phase0/p0a/34_composition_weak_decision.py` — `*_bp` aliases
- `phase0/p0a/13_calibrate_annotator.py` — `failed_coverage` notes
- `submit/p0a/run_composition_weak_hygiene.sh` — QC + HMMER annotate only
- `submit/p0a/run_composition_weak_rebuild_a.sh` — **new** confirmatory A rebuild
- `submit/p0a/run_composition_weak_ac.sh` — header clarifies descriptive AC

---

## Next on LRC (after pull)

```bash
sbatch submit/p0a/run_composition_weak_hygiene.sh          # L3/HMMER + QC note
# only if zero-id pile warrants confirmatory rebuild:
sbatch submit/p0a/run_composition_weak_rebuild_a.sh
```

Paste `remote_family_slice_qc.md` zero-id fraction before updating the Phase 1B narrative. Do **not** claim a MoE win from hygiene alone.
