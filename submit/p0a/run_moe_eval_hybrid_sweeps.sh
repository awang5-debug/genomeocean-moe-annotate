#!/bin/bash
#SBATCH --job-name=p0a_hybrid_sw
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_hybrid_sw_%j.out
#SBATCH --error=phase0/logs/p0a_hybrid_sw_%j.err

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/atlas phase0/retrieval

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
FEATURES="${REPO_DIR}/phase0/features"
F2="${FEATURES}/F2.npy"
OUT="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_metrics.tsv"

run_hybrid() {
    local split_policy="$1"
    local identity="$2"
    local fuse_views="$3"
    local fresh_flag="$4"
    local atlas="${REPO_DIR}/phase0/atlas/atlas_A1_${split_policy}_members.tsv"
    local extra=()
    [ "${fresh_flag}" = "fresh" ] && extra+=(--fresh)

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${split_policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        --features-dir "${FEATURES}" \
        --atlas-members "${atlas}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field broad \
        --identity "${identity}" \
        --ks 1,5,10 \
        --skip-single-views \
        --fuse-views "${fuse_views}" \
        --output "${OUT}" \
        "${extra[@]}"
}

FIRST=fresh
for split in random leave_genus; do
  for identity in medium hard very_hard; do
    run_hybrid "${split}" "${identity}" "F9,BC3_aa" "${FIRST}"
    FIRST=append
    run_hybrid "${split}" "${identity}" "F7,BC3_aa" append
  done
done

echo "Done: ${OUT}"
