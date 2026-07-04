#!/bin/bash
#SBATCH --job-name=p0a_moe_eval
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_moe_eval_%j.out
#SBATCH --error=phase0/logs/p0a_moe_eval_%j.err

# MoE-native retrieval eval: F1–F7 only (no composition baselines).
# Picks PRIMARY_VIEW from best random|broad@10 (medium) after run.
#
# Prereqs: phase0/features/F2.npy (+ F3–F7 after re-extraction merge)
#
# Usage:
#   sbatch submit/p0a/run_moe_eval_native.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/atlas phase0/retrieval phase0/reports

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
FEATURES="${REPO_DIR}/phase0/features"
F2="${FEATURES}/F2.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
OUT="${REPO_DIR}/phase0/retrieval/moe_native_metrics.tsv"
REPORT="${REPO_DIR}/phase0/reports/moe_native_summary.md"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

run_eval() {
    local split_policy="$1"
    local label_field="$2"
    local fresh_flag="$3"

    echo ">>> atlas build (${split_policy}) using MoE primary features"
    # Atlas capacity uses F2 row filter; F7 used at retrieval if available
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${split_policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"

    local extra=()
    [ "${fresh_flag}" = "fresh" ] && extra+=(--fresh)

    echo ">>> MoE-native retrieval ${split_policy} | ${label_field}"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        --features-dir "${FEATURES}" \
        --atlas-members "${ATLAS}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field "${label_field}" \
        --identity medium \
        --moe-only \
        --output "${OUT}" \
        "${extra[@]}"
}

run_eval random broad fresh
run_eval random genus append
run_eval leave_genus broad append
run_eval leave_genus genus append

echo ">>> MoE-native summary report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/18_moe_native_summary.py" \
    --metrics "${OUT}" \
    --manifest "${FEATURES}/feature_manifest.json" \
    --output "${REPORT}"

echo ""
echo "Done."
echo "  Metrics:  ${OUT}"
echo "  Summary:  ${REPORT}"
cat "${REPORT}"
