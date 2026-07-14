# Response — Composition-weak LRC results critical review (2026-07-14)

**Review:** `team_reviews/2026-07-14_composition_weak_lrc_results_critical_review.md`  
**Results commit:** `8028b6e`

## Stance

| Review claim | Stance |
|--------------|--------|
| A/C Fail is scientifically credible | **Accept** |
| Precision/MRR strengthen the negative | **Accept** |
| Unlikely inverted MoE/BC3 bug | **Accept** |
| Regime B incomplete, not failed | **Accept** |
| Remote default-zero id risk — QC required | **Accept** — implement QC + tighter rebuild option |
| Calibration JSON misleading when fit fails | **Accept** — `fit_status` + null `chosen_threshold` |
| L3 n_called=0 needs diagnosis | **Accept** — root cause: annotator used **empty GFF** labels, not HMMER |
| A is mild composition stress; C is weak as BC3-stress | **Accept** (interpretation) |
| Do not P0-B / do not rematch full-pool | **Accept** |

## Implemented fixes

| Fix | Where |
|-----|--------|
| Remote slice: track `n_m8_same_family_hits` / `id_source`; default `--max-seqs 1000`; `--require-observed-pident` | `30_build_remote_family_slice.py` |
| Offline QC report (zero-id fraction + histogram) | `35_remote_family_slice_qc.py` |
| AC submit runs QC; A+C decision says B incomplete | `run_composition_weak_ac.sh`, `34_*` |
| Calibrator `fit_status` / null threshold / deploy fallback | `13_calibrate_annotator.py`, `12` loader |
| Annotator prefers HMMER family labels | `run_annotate_moe_v2.sh` |
| L3 diagnostics in Phase 1C report | `28_annotator_phase1c_report.py` |
| Hygiene SLURM job | `submit/p0a/run_composition_weak_hygiene.sh` |

## LRC next (hygiene only)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull
sbatch submit/p0a/run_composition_weak_hygiene.sh
# Optional if QC shows high zero-id pile:
# REBUILD_REMOTE=1 sbatch submit/p0a/run_composition_weak_hygiene.sh
```

## Science path after hygiene

- Confirmatory path B remains **Fail on A** unless science lead re-locks.
- Finish or abandon fragment MoE extract (Regime B) separately.
- Prefer product reframing or locked F6/F8 — not more pooling.
