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

# Hybrid fusions vs composition control.
# Always runs F7+BC3_aa. Runs F9+BC3_aa only when F9.npy exists.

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
PER_Q="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_per_query.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
[ -f "${FEATURES}/F7.npy" ] || { echo "ERROR: missing ${FEATURES}/F7.npy" >&2; exit 1; }

HAS_F9=0
if [ -f "${FEATURES}/F9.npy" ]; then
    HAS_F9=1
    echo "INFO: F9 present — will fuse F9+BC3_aa and F7+BC3_aa"
else
    echo "WARN: F9.npy missing — will fuse F7+BC3_aa only (still a useful hybrid control)." >&2
fi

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
        --per-query-output "${PER_Q}" \
        --output "${OUT}" \
        "${extra[@]}"
}

FIRST=fresh
for split in random leave_genus; do
  for identity in medium hard very_hard; do
    if [ "${HAS_F9}" -eq 1 ]; then
      run_hybrid "${split}" "${identity}" "F9,BC3_aa" "${FIRST}"
      FIRST=append
    fi
    run_hybrid "${split}" "${identity}" "F7,BC3_aa" "${FIRST}"
    FIRST=append
  done
done

echo "Done: ${OUT}"
if [ -f "${PER_Q}" ]; then
    echo "Per-query: ${PER_Q} ($(wc -l < "${PER_Q}") lines)"
fi
