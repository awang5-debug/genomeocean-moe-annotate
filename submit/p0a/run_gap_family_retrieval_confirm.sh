#!/bin/bash
#SBATCH --job-name=p0a_gap_fam_ret
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_gap_family_retrieval_%j.out
#SBATCH --error=phase0/logs/p0a_gap_family_retrieval_%j.err

# Workstream A prereq (tipped mode b): CPU family-field retrieval on sealed
# confirmation DIAMOND gap IDs. Does NOT overwrite broad gap_confirm artifacts.
#
#   sbatch submit/p0a/run_gap_family_retrieval_confirm.sh
# Then:
#   FAMILY_MODE=family_retrieval sbatch submit/p0a/run_gap_metric_sensitivity.sh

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
VEC="${CDS_DIR}/cds_vectors.npz"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
FEATURES="${PHASE2_FEATURES_DIR:-${REPO_DIR}/phase0/features_phase2}"
ATLAS="${PHASE2_ATLAS_MEMBERS:-${REPO_DIR}/phase0/atlas/phase2_development_atlas_members.tsv}"
GAP_IDS="${REPO_DIR}/phase0/diamond_phase2/confirm/gap_query_ids.tsv"
OUT_DIR="${REPO_DIR}/phase0/retrieval_phase2/gap_confirm/family"
mkdir -p phase0/logs "${OUT_DIR}"

HMMER_PHASE2="${REPO_DIR}/phase0/labels_phase2/family_labels_hmmer.tsv"
HMMER_PHASE1="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
HMMER=""
if [[ -f "${HMMER_PHASE2}" ]]; then
  HMMER="${HMMER_PHASE2}"
elif [[ -f "${HMMER_PHASE1}" ]]; then
  HMMER="${HMMER_PHASE1}"
  echo "WARN: using Phase1 HMMER labels — prefer labels_phase2 after run_phase2_traditional_labels.sh"
fi
FAM_ARGS=()
if [[ -n "${HMMER}" ]]; then
  FAM_ARGS=(--family-labels "${HMMER}")
  echo "family_labels=${HMMER}"
else
  echo "WARN: no HMMER family labels — using primary_family_label from metadata if present"
fi

for f in "${META}" "${VEC}" "${PANEL}" "${FEATURES}/F2.npy" "${FEATURES}/F7_pca20.npy" \
         "${ATLAS}" "${GAP_IDS}"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

echo "=== Confirmation gap FAMILY retrieval (CPU) ==="
echo "GAP_IDS=${GAP_IDS}"
echo "OUT_DIR=${OUT_DIR}"
echo "ATLAS=${ATLAS}"

run_view() {
  local VIEW="$1"
  local TAG="$2"
  local PQ="${OUT_DIR}/${TAG}_family_per_query.tsv"
  echo ">>> family retrieval view=${VIEW} tag=${TAG}"
  "${PYTHON}" phase0/p0a/08_retrieval.py \
    --metadata "${META}" \
    --vectors "${VEC}" \
    --f2 "${FEATURES}/F2.npy" \
    --features-dir "${FEATURES}" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field family \
    --min-family-atlas 5 \
    "${FAM_ARGS[@]}" \
    --views "${VIEW}" \
    --query-ids-file "${GAP_IDS}" \
    --export-topk-neighbors \
    --fresh \
    --paired-common-pool \
    --output "${OUT_DIR}/${TAG}_family_metrics.tsv" \
    --per-query-output "${PQ}"

  echo ">>> optional family predictions via 61"
  "${PYTHON}" phase0/p0a/61_gap_neighbors_to_predictions.py \
    --per-query "${PQ}" \
    --metadata "${META}" \
    --method "${TAG}_family" \
    --feature-view "${VIEW}" \
    --label-field family \
    "${FAM_ARGS[@]}" \
    --output "${OUT_DIR}/${TAG}_family_predictions.tsv"
}

# Same feature views as sealed broad gap confirm
run_view F7_pca20 MoE_gap
run_view BC3_aa BC3_aa

ls -lh "${OUT_DIR}"/MoE_gap_family_per_query.tsv \
       "${OUT_DIR}"/BC3_aa_family_per_query.tsv
echo "=== family retrieval done — next: FAMILY_MODE=family_retrieval sbatch submit/p0a/run_gap_metric_sensitivity.sh ==="
