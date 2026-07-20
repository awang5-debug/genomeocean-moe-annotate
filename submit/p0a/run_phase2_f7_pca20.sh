#!/bin/bash
#SBATCH --job-name=p0a_phase2_f7pca
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_phase2_f7pca_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_f7pca_%j.err

# Build Phase 2 F7_pca20 (PCA fit on development atlas members only).
#
# Prereqs: features_phase2/F2.npy F5.npy F7.npy + cds_phase2 metadata.
#   sbatch submit/p0a/run_phase2_f7_pca20.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
META="${CDS_DIR}/cds_metadata.tsv"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
FEATURES="${PHASE2_FEATURES_DIR:-${REPO_DIR}/phase0/features_phase2}"
ATLAS="${PHASE2_ATLAS_MEMBERS:-${REPO_DIR}/phase0/atlas/phase2_development_atlas_members.tsv}"

mkdir -p phase0/logs phase0/atlas "${FEATURES}"

echo "=== Phase 2 F7_pca20 ==="
for f in "${META}" "${PANEL}" "${FEATURES}/F2.npy" "${FEATURES}/F5.npy"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

echo ">>> atlas members (development)"
"${PYTHON}" phase0/p0a/60_build_phase2_atlas_members.py \
  --panel "${PANEL}" \
  --metadata "${META}" \
  --role development \
  --output "${ATLAS}"

echo ">>> PCA-reduced views (incl. F7_pca20)"
"${PYTHON}" phase0/p0a/36_build_reduced_views.py \
  --features-dir "${FEATURES}" \
  --metadata "${META}" \
  --atlas-members "${ATLAS}" \
  --panel "${PANEL}" \
  --forbid-phase2-roles confirmation \
  --ranks 20 \
  --no-f2-pca20 \
  --no-secondary-views

ls -lh "${FEATURES}/F7_pca20.npy"
echo "=== done ==="
