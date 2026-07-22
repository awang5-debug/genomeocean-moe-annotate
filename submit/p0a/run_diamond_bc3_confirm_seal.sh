#!/bin/bash
#SBATCH --job-name=p0a_diamond_bc3_seal
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_diamond_bc3_seal_%j.out
#SBATCH --error=phase0/logs/p0a_diamond_bc3_seal_%j.err

# Workstream B: seal literal DIAMOND_BC3 on confirmation.
# Does NOT retune calibration. Does NOT reopen MoE.
#
# Prerequisites (LRC):
#   phase0/calibration/phase2_selective_calibration.json
#   phase0/diamond_phase2/confirm/diamond_predictions.tsv  (or BOUND)
#   phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv
#
#   sbatch submit/p0a/run_diamond_bc3_confirm_seal.sh
#   bash submit/p0a/run_diamond_bc3_confirm_seal.sh   # interactive

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

mkdir -p phase0/logs phase0/reports team_reviews/artifacts \
  phase0/diamond_phase2/confirm

CAL="${PHASE2_CALIBRATION:-phase0/calibration/phase2_selective_calibration.json}"
RAW_DIAMOND="${PHASE2_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions.tsv}"
BOUND="${PHASE2_BOUND_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions_bound.tsv}"
BC3="${PHASE2_BC3_GAP_PREDICTIONS:-phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv}"
STACK="${PHASE2_STACK_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_bc3_stack_predictions.tsv}"
EVAL_MD="${PHASE2_STACK_EVAL:-phase0/reports/phase2_coverage_annotator_confirmation.md}"
DECISION_MD="${PHASE2_STACK_DECISION:-phase0/reports/phase2_coverage_decision.md}"
SEAL_MD="${PHASE2_BC3_SEAL:-phase0/reports/phase2_diamond_bc3_confirm.md}"

require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }

echo "=== Workstream B DIAMOND_BC3 confirm seal ==="
echo "REPO=${REPO_DIR}"
echo "code_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"
echo "CAL=${CAL}"
echo "RAW_DIAMOND=${RAW_DIAMOND}"
echo "BOUND=${BOUND}"
echo "BC3=${BC3}"
echo "STACK=${STACK}"

require_file "${CAL}"
require_file "${BC3}"

# Bind confirmation DIAMOND if bound file missing or FORCE_REBIND=1
if [ "${FORCE_REBIND:-0}" = "1" ] || [ ! -f "${BOUND}" ]; then
  require_file "${RAW_DIAMOND}"
  echo "=== bind-confirm ==="
  "${PYTHON}" phase0/p0a/58_bind_selective_calibration.py \
    --predictions "${RAW_DIAMOND}" \
    --calibration "${CAL}" \
    --output "${BOUND}"
else
  echo "=== bind-confirm skipped (exists: ${BOUND}; set FORCE_REBIND=1 to redo) ==="
fi
require_file "${BOUND}"

echo "=== stitch DIAMOND_BC3 ==="
"${PYTHON}" phase0/p0a/65_stitch_diamond_bc3.py \
  --diamond-predictions "${BOUND}" \
  --bc3-gap-predictions "${BC3}" \
  --output "${STACK}"

echo "=== evaluate-confirm (stack) ==="
"${PYTHON}" phase0/p0a/47_evaluate_phase2_annotator.py \
  --predictions "${STACK}" \
  --calibration "${CAL}" \
  --role confirmation \
  --output "${EVAL_MD}"

echo "=== decision (no MoE tip required for DIAMOND_BC3) ==="
"${PYTHON}" phase0/p0a/48_phase2_decision.py \
  --confirmation-json "${EVAL_MD%.md}.json" \
  --output "${DECISION_MD}"

echo "=== seal package ==="
"${PYTHON}" phase0/p0a/66_seal_diamond_bc3_confirm.py \
  --confirmation-json "${EVAL_MD%.md}.json" \
  --decision-json "${DECISION_MD%.md}.json" \
  --stitch-provenance "${STACK%.tsv}.provenance.json" \
  --stack-predictions "${STACK}" \
  --remote-identity-provenance "${RAW_DIAMOND}.remote_identity.provenance.json" \
  --output "${SEAL_MD}" \
  --team-reviews-copy team_reviews/artifacts/phase2_diamond_bc3_confirm.md

echo "=== summary ==="
"${PYTHON}" - <<PY
import json
from pathlib import Path
seal = json.loads(Path("${SEAL_MD%.md}.json").read_text())
dec = seal.get("decision") or {}
vs = seal.get("vs_DIAMOND_only") or {}
print("status", dec.get("status"))
print("product_recommendation", dec.get("product_recommendation"))
print("calibration_sha256", seal.get("calibration_sha256"))
print("power_status", seal.get("power_status"))
print("DIAMOND_only prec/cov", vs.get("DIAMOND_only_broad_precision"), vs.get("DIAMOND_only_broad_coverage"))
print("DIAMOND_BC3  prec/cov", vs.get("DIAMOND_BC3_broad_precision"), vs.get("DIAMOND_BC3_broad_coverage"))
print("coverage_lift", vs.get("coverage_lift_bc3_minus_only"))
st = (seal.get("stitch_provenance") or {}).get("stats") or {}
print("stitch", {k: st.get(k) for k in (
    "n_stack_diamond_call", "n_stack_bc3_fill", "n_stack_abstain", "n_gap_missing_bc3"
)})
PY

echo "=== artifacts ==="
ls -lh "${STACK}" "${EVAL_MD%.md}.json" "${DECISION_MD%.md}.json" \
  "${SEAL_MD}" "${SEAL_MD%.md}.json" \
  team_reviews/artifacts/phase2_diamond_bc3_confirm.{md,json}
echo "BANNER: Workstream B seal complete; MoE-on-gaps stays CLOSED"
