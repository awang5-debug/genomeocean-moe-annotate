#!/bin/bash
#SBATCH --job-name=p0a_concordant_rescue
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_concordant_rescue_%j.out
#SBATCH --error=phase0/logs/p0a_concordant_rescue_%j.err

# Non-product concordant MoE-rescue complementarity dossier.
# Post-family refresh: pass identity + family per-query when present.
# Does NOT authorize MoE Pass / DIAMOND_MoE_BC3 / entropy GPU / D1.
#
#   sbatch submit/p0a/run_moe_concordant_rescue_dossier.sh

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

SEALED="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/gap_moe_vs_bc3_predictions.tsv"
MOE_PQ="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/MoE_gap_per_query.tsv"
BC3_PQ="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/BC3_aa_per_query.tsv"
META="${REPO_DIR}/phase0/cds_phase2/cds_metadata.tsv"
DIAMOND_PQ="${REPO_DIR}/phase0/diamond_phase2/confirm/diamond_per_query.tsv"
F5="${REPO_DIR}/phase0/features_phase2/F5.npy"
OUT="${REPO_DIR}/phase0/reports/moe_concordant_rescue_dossier.md"
IDENTITY="${PHASE2_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions.tsv}"
MOE_FAM="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/family/MoE_gap_family_per_query.tsv"
BC3_FAM="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/family/BC3_aa_family_per_query.tsv"

require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }

echo "=== concordant MoE-rescue dossier (non-product) ==="
echo "REPO=${REPO_DIR}"
echo "code_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"

require_file "${SEALED}"
require_file "${MOE_PQ}"
require_file "${BC3_PQ}"
require_file "${META}"

F5_ARGS=()
if [ -f "${F5}" ]; then
  F5_ARGS=(--f5 "${F5}" --cds-ids "${META}")
else
  echo "WARN: missing F5 — Q1 entropy may be incomplete"
fi

DIAMOND_ARGS=()
if [ -f "${DIAMOND_PQ}" ]; then
  DIAMOND_ARGS=(--diamond-per-query "${DIAMOND_PQ}")
else
  echo "WARN: missing diamond per-query — Q4 unknown"
fi

ID_ARGS=()
if [ -f "${IDENTITY}" ]; then
  ID_ARGS=(--identity-predictions "${IDENTITY}")
  echo "identity_predictions=${IDENTITY}"
else
  echo "WARN: missing identity predictions — remote slice incomplete"
fi

FAM_ARGS=()
if [ -f "${MOE_FAM}" ] && [ -f "${BC3_FAM}" ]; then
  FAM_ARGS=(
    --moe-family-per-query "${MOE_FAM}"
    --bc3-family-per-query "${BC3_FAM}"
  )
  echo "family_per_query present (R_family refresh)"
else
  echo "WARN: family per-query missing — R_family incomplete"
fi

"${PYTHON}" phase0/p0a/67_moe_concordant_rescue_dossier.py \
  --sealed-predictions "${SEALED}" \
  --moe-per-query "${MOE_PQ}" \
  --bc3-per-query "${BC3_PQ}" \
  --metadata "${META}" \
  "${DIAMOND_ARGS[@]}" \
  "${F5_ARGS[@]}" \
  "${ID_ARGS[@]}" \
  "${FAM_ARGS[@]}" \
  --output "${OUT}" \
  --team-reviews-copy team_reviews/artifacts/moe_concordant_rescue_dossier.md

echo "=== summary ==="
"${PYTHON}" - <<PY
import json
from pathlib import Path
d = json.loads(Path("${OUT%.md}.json").read_text())
print("status", d.get("status"))
print("n_concordant", (d.get("sets") or {}).get("n_concordant"))
print("decision", (d.get("decision") or {}).get("decision"))
print("q2", ((d.get("niches") or {}).get("q2_multidomain") or {}).get("status"))
print("remote_slice", (d.get("remote_rescue_slice") or {}).get("status"))
print("r_family", (d.get("r_family_concordant") or {}).get("n"))
print("product_pass_authorized", d.get("product_pass_authorized"))
PY

ls -lh "${OUT}" "${OUT%.md}.json" \
  team_reviews/artifacts/moe_concordant_rescue_dossier.{md,json}
echo "BANNER: concordant dossier written (non-product)"
