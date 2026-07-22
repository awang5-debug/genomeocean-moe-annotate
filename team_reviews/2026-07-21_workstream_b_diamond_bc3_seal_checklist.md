# Workstream B — DIAMOND_BC3 seal checklist

**Date:** 2026-07-21  
**Branch:** `retrieval-based-pipeline-awang`  
**Status:** code ready; run seal on LRC

---

## Claim

Seal literal confirmation method **`DIAMOND_BC3`**: selective DIAMOND calls + `BC3_aa` on formal gaps; side-by-side vs `DIAMOND_only`; calibration SHA bound; no MoE reopen.

## Inputs (LRC)

| Artifact | Path |
|----------|------|
| Locked calibration | `phase0/calibration/phase2_selective_calibration.json` |
| Confirm DIAMOND preds | `phase0/diamond_phase2/confirm/diamond_predictions.tsv` |
| BC3 on gaps | `phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv` |

Optional: existing bound file `phase0/diamond_phase2/confirm/diamond_predictions_bound.tsv` (rebind with `FORCE_REBIND=1`).

## Preflight (LRC)

```bash
cd /global/scratch/users/awang5/genomeocean-moe-j
git pull   # or rsync from Dori

test -f phase0/calibration/phase2_selective_calibration.json
test -f phase0/diamond_phase2/confirm/diamond_predictions.tsv
test -f phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv

# quick counts
python3 - <<'PY'
import csv
from pathlib import Path
d=list(csv.DictReader(open("phase0/diamond_phase2/confirm/diamond_predictions.tsv"), delimiter="\t"))
b=list(csv.DictReader(open("phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv"), delimiter="\t"))
print("diamond", len(d), "gap", sum(1 for r in d if r.get("is_gap")=="1"), "abstain", sum(1 for r in d if r.get("abstain") in {"1","True","true"}))
print("bc3", len(b), "methods", sorted({r.get("method") for r in b}))
PY
```

## Run

```bash
sbatch submit/p0a/run_diamond_bc3_confirm_seal.sh
# or interactive:
bash submit/p0a/run_diamond_bc3_confirm_seal.sh
```

Equivalent staged form:

```bash
PHASE2_STAGES=bind-confirm,stitch-bc3,evaluate-confirm,decision,seal-bc3 \
PHASE2_CONFIRM_PREDICTIONS=phase0/diamond_phase2/confirm/diamond_predictions.tsv \
PHASE2_BC3_GAP_PREDICTIONS=phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv \
bash submit/p0a/run_phase2_coverage_annotator.sh
```

## Expected outputs

| File | Role |
|------|------|
| `phase0/diamond_phase2/confirm/diamond_bc3_stack_predictions.tsv` | methods `DIAMOND` + `DIAMOND_BC3` |
| `phase0/reports/phase2_coverage_annotator_confirmation.{json,md}` | 47 eval |
| `phase0/reports/phase2_coverage_decision.{json,md}` | 48 decision |
| `phase0/reports/phase2_diamond_bc3_confirm.{json,md}` | **B seal package** |
| `team_reviews/artifacts/phase2_diamond_bc3_confirm.{json,md}` | sync copy |

## Pass / Fail

Per locked Phase 2 targets (unless tip amends): broad prec ≥ 0.85 at cov ≥ 0.20 on confirmation. Family = supporting only. Remote-identity = supporting (may be empty if DIAMOND rows lack `max_atlas_identity`).

## Forbidden

- Entropy GPU / reopen MoE-on-gaps  
- Length D1 / panel expansion  
- MoE Pass from Workstream A  
- “All-def Fail strengthened” until Phase2 family labels complete  

## Sync back to Dori

```bash
# from LRC after seal
rsync -avP \
  phase0/reports/phase2_diamond_bc3_confirm.{json,md} \
  phase0/reports/phase2_coverage_annotator_confirmation.{json,md} \
  phase0/reports/phase2_coverage_decision.{json,md} \
  team_reviews/artifacts/phase2_diamond_bc3_confirm.{json,md} \
  awang5@jgi-interactive05.jgi.lbl.gov:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/PLACEHOLDER/
```

Adjust destination paths to match Dori checkout layout; prefer copying into the same relative paths under the Dori repo.
