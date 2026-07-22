#!/bin/bash
#SBATCH --job-name=p0a_phase2_E
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=phase0/logs/p0a_phase2_decision_package_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_decision_package_%j.err

# Workstream E: assemble Pass + MoE-gap status + concordant negative + non-claims.
#
# Prerequisites: B seal, gap_metric_sensitivity, concordant dossier artifacts.
#   sbatch submit/p0a/run_phase2_decision_package.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

mkdir -p phase0/logs phase0/reports team_reviews/artifacts

SEAL="${PHASE2_BC3_SEAL_JSON:-team_reviews/artifacts/phase2_diamond_bc3_confirm.json}"
SENS="${PHASE2_GAP_SENS_JSON:-team_reviews/artifacts/gap_metric_sensitivity.json}"
CONC="${PHASE2_CONCORDANT_JSON:-team_reviews/artifacts/moe_concordant_rescue_dossier.json}"
OUT="${PHASE2_DECISION_PACKAGE:-phase0/reports/phase2_decision_package.md}"

# Prefer team_reviews; fall back to phase0/reports
if [ ! -f "${SEAL}" ] && [ -f phase0/reports/phase2_diamond_bc3_confirm.json ]; then
  SEAL=phase0/reports/phase2_diamond_bc3_confirm.json
fi
if [ ! -f "${SENS}" ] && [ -f phase0/reports/gap_metric_sensitivity.json ]; then
  SENS=phase0/reports/gap_metric_sensitivity.json
fi
if [ ! -f "${CONC}" ] && [ -f phase0/reports/moe_concordant_rescue_dossier.json ]; then
  CONC=phase0/reports/moe_concordant_rescue_dossier.json
fi

require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }
require_file "${SEAL}"

echo "=== Workstream E decision package ==="
echo "SEAL=${SEAL}"
echo "SENS=${SENS}"
echo "CONC=${CONC}"

"${PYTHON}" phase0/p0a/69_phase2_decision_package.py \
  --seal-json "${SEAL}" \
  --gap-sensitivity-json "${SENS}" \
  --concordant-json "${CONC}" \
  --output "${OUT}" \
  --team-reviews-copy team_reviews/artifacts/phase2_decision_package.md

"${PYTHON}" - <<PY
import json
from pathlib import Path
pkg = json.loads(Path("${OUT}".replace(".md", ".json")).read_text())
s = pkg["summary"]
print("product_pass", s.get("product_pass"))
print("external_packaging_complete", s.get("external_packaging_complete"))
print("moe_gap_status", s.get("moe_gap_status"))
print("strengthen_sealed_fail_allowed", s.get("strengthen_sealed_fail_allowed"))
print("concordant_decision", s.get("concordant_decision"))
print("moe_as_default_gap_filler", s.get("moe_as_default_gap_filler"))
PY

ls -lh "${OUT}" "${OUT%.md}.json" \
  team_reviews/artifacts/phase2_decision_package.{md,json}
echo "BANNER: Workstream E decision package written"
