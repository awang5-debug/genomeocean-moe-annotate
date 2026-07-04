#!/bin/bash
#SBATCH --job-name=p0a_ann_moe
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=2:00:00
#SBATCH --output=phase0/logs/p0a_annotate_moe_%j.out
#SBATCH --error=phase0/logs/p0a_annotate_moe_%j.err

# MoE-derived kNN broad-label annotator (default F7, fallback F2).
# Does NOT use composition baselines.
#
# Usage:
#   MOE_VIEW=F7 sbatch submit/p0a/run_annotate_moe.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/annotations phase0/atlas

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
FEATURES="${REPO_DIR}/phase0/features"
F2="${FEATURES}/F2.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_random_members.tsv"
MOE_VIEW="${MOE_VIEW:-F7}"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

echo ">>> atlas build (random split)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${METADATA}" \
    --features "${F2}" \
    --atlas-id A1 \
    --split-policy random \
    --output-dir "${REPO_DIR}/phase0/atlas"

OUT="${REPO_DIR}/phase0/annotations/query_broad_moe_${MOE_VIEW}.tsv"
echo ">>> MoE annotator view=${MOE_VIEW}"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    --features-dir "${FEATURES}" \
    --atlas-members "${ATLAS}" \
    --feature-view "${MOE_VIEW}" \
    --split-policy random \
    --identity medium \
    --output "${OUT}"

echo ">>> export top-k neighbors for review"
TOPK_OUT="${REPO_DIR}/phase0/retrieval/retrieval_topk_moe_${MOE_VIEW}.tsv"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/14_export_retrieval_topk.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    --features-dir "${FEATURES}" \
    --atlas-members "${ATLAS}" \
    --feature-view "${MOE_VIEW}" \
    --split-policy random \
    --identity medium \
    --max-queries 200 \
    --output "${TOPK_OUT}"

echo ""
echo "Done."
echo "  Annotations: ${OUT}"
echo "  Top-k:       ${TOPK_OUT}"
wc -l "${OUT}" || true
