#!/bin/bash
#SBATCH --job-name=p0a_moe_merge
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=0:30:00
#SBATCH --output=phase0/logs/p0a_moe_merge_%j.out
#SBATCH --error=phase0/logs/p0a_moe_merge_%j.err

# Merge per-genome routing shards → F1.npy aligned to cds_metadata.tsv.
#
# Usage:
#   bash submit/p0a/run_moe_merge_f1.sh
#   sbatch submit/p0a/run_moe_merge_f1.sh
#
# After array extraction:
#   ARRAY_ID=$(sbatch --parsable submit/p0a/run_moe_extract_genome.sh)
#   sbatch --dependency=afterok:${ARRAY_ID} submit/p0a/run_moe_merge_f1.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"

SHARDS="${REPO_DIR}/phase0/features/routing_shards"
MERGED="${REPO_DIR}/phase0/features/routing_merged"
MODEL_NAME="moe_f1"

echo ">>> merge shards"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_merge_routing_shards.py" \
    --routing_dir "${SHARDS}" \
    --model_name "${MODEL_NAME}" \
    --output_dir "${MERGED}" \
    --output_model_name moe_f1_merged

echo ">>> align to cds_metadata.tsv"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_align_f1_to_metadata.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --routing_dir "${MERGED}" \
    --model_name moe_f1_merged \
    --output "${REPO_DIR}/phase0/features/F1.npy"

echo ">>> F2 (CLR) from F1"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f2.py" \
    --f1 "${REPO_DIR}/phase0/features/F1.npy" \
    --output "${REPO_DIR}/phase0/features/F2.npy"

echo "NOTE: for F3–F7 use submit/p0a/run_moe_merge_features.sh after re-extraction"

echo "Done: phase0/features/F1.npy F2.npy"
