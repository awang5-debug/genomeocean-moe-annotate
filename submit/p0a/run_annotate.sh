#!/bin/bash
#SBATCH --job-name=p0a_annotate
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=2:00:00
#SBATCH --output=phase0/logs/p0a_annotate_%j.out
#SBATCH --error=phase0/logs/p0a_annotate_%j.err

# Hybrid retrieval benchmark + kNN broad-label annotator.
#
# Usage:
#   sbatch submit/p0a/run_annotate.sh
#   bash submit/p0a/run_annotate.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/annotations phase0/retrieval

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
F2="${REPO_DIR}/phase0/features/F2.npy"
F1="${REPO_DIR}/phase0/features/F1.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
HYBRID_OUT="${REPO_DIR}/phase0/retrieval/hybrid_metrics.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}" "${ATLAS}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done

if [ -z "${PYTHON:-}" ] || ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: PYTHON not set — source phase0/p0a/env.sh" >&2
    exit 1
fi

F1_ARG=()
if [ -f "${F1}" ]; then
    F1_ARG=(--f1 "${F1}")
    echo "F1 found: ${F1}"
else
    echo "NOTE: F1 not found — hybrid/annotate use F2 + baselines only"
fi

run_hybrid_eval() {
    local label_field="$1"
    local fresh_flag="${2:-}"
    local extra=()
    if [ "${fresh_flag}" = "fresh" ]; then
        extra+=(--fresh)
    fi
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --label-field "${label_field}" \
        --identity medium \
        --skip-single-views \
        --fuse-views F2,BC3_aa \
        --output "${HYBRID_OUT}" \
        "${extra[@]}"
}

echo ">>> hybrid retrieval (F2 + BC3_aa), broad@10 medium"
run_hybrid_eval broad fresh

echo ">>> hybrid retrieval (F2 + BC3_aa), genus@10 medium"
run_hybrid_eval genus

echo ">>> annotator: F2 majority vote"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    "${F1_ARG[@]+"${F1_ARG[@]}"}" \
    --atlas-members "${ATLAS}" \
    --feature-view F2 \
    --output "${REPO_DIR}/phase0/annotations/query_broad_F2.tsv"

echo ">>> annotator: hybrid F2+BC3_aa majority vote"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    "${F1_ARG[@]+"${F1_ARG[@]}"}" \
    --atlas-members "${ATLAS}" \
    --feature-view fuse:F2,BC3_aa \
    --output "${REPO_DIR}/phase0/annotations/query_broad_hybrid.tsv"

echo ""
echo "Done."
echo "  Hybrid metrics:  ${HYBRID_OUT}"
echo "  F2 predictions:  phase0/annotations/query_broad_F2.tsv"
echo "  Hybrid preds:    phase0/annotations/query_broad_hybrid.tsv"
