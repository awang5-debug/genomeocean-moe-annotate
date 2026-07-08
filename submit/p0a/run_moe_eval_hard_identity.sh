#!/bin/bash
#SBATCH --job-name=p0a_moe_hard
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_moe_hard_%j.out
#SBATCH --error=phase0/logs/p0a_moe_hard_%j.err

# Fair MoE vs composition at HARD identity settings only.
# Compares F7, F2 (MoE) vs BC3_aa, BC2_codon at cluster_70 and cluster_50 masking.
# This is the scientifically meaningful BC3_aa comparison (not medium/easy).
#
# Usage:
#   sbatch submit/p0a/run_moe_eval_hard_identity.sh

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
OUT="${REPO_DIR}/phase0/retrieval/moe_hard_identity_metrics.tsv"
PER_Q="${REPO_DIR}/phase0/retrieval/moe_hard_identity_per_query.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

# Use F7 if present, else F2; always include BC3_aa and BC2_codon as baselines
VIEWS="F7,F2,BC3_aa,BC2_codon"
if [ ! -f "${FEATURES}/F7.npy" ]; then
    echo "NOTE: F7.npy missing — eval will skip unavailable views"
    VIEWS="F2,BC3_aa,BC2_codon"
fi

run_block() {
    local split_policy="$1"
    local fresh_flag="$2"
    local atlas="${REPO_DIR}/phase0/atlas/atlas_A1_${split_policy}_members.tsv"

    echo ">>> atlas build (${split_policy})"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${split_policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"

    local extra=()
    [ "${fresh_flag}" = "fresh" ] && extra+=(--fresh)

    echo ">>> hard-identity comparison ${split_policy} | broad | views=${VIEWS}"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        --features-dir "${FEATURES}" \
        --atlas-members "${atlas}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field broad \
        --identity hard \
        --identity very_hard \
        --ks 1,5,10 \
        --views "${VIEWS}" \
        --per-query-output "${PER_Q}" \
        --output "${OUT}" \
        "${extra[@]}"
}

run_block random fresh
run_block leave_genus append

echo ">>> hard-identity comparison report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/19_moe_hard_identity_summary.py" \
    --metrics "${OUT}" \
    --output "${REPO_DIR}/phase0/reports/moe_hard_identity_summary.md"

echo ""
echo "Done."
cat "${REPO_DIR}/phase0/reports/moe_hard_identity_summary.md"
