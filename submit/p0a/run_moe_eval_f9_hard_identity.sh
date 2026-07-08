#!/bin/bash
#SBATCH --job-name=p0a_f9_hard
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_f9_hard_%j.out
#SBATCH --error=phase0/logs/p0a_f9_hard_%j.err

# Hard/very_hard MoE vs composition. Includes F9 views when present; always
# includes F7/F2 + BC3_aa/BC2_codon so the job remains useful without F9.npy.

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
OUT="${REPO_DIR}/phase0/retrieval/f9_hard_identity_metrics.tsv"
PER_Q="${REPO_DIR}/phase0/retrieval/f9_hard_identity_per_query.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

VIEW_LIST=()
for v in F9 F9_300 F9_600 F9_900 F7 F2; do
    if [ -f "${FEATURES}/${v}.npy" ]; then
        VIEW_LIST+=("${v}")
    fi
done
VIEW_LIST+=(BC3_aa BC2_codon)
VIEWS=$(IFS=,; echo "${VIEW_LIST[*]}")
echo "INFO: hard-identity views: ${VIEWS}"
if [ ! -f "${FEATURES}/F9.npy" ]; then
    echo "WARN: F9.npy missing — comparisons will use available MoE views only." >&2
fi

run_block() {
    local split_policy="$1"
    local fresh_flag="$2"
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

echo ">>> F9/hard summary diagnostics (if available)"
if [ -f "${OUT}" ]; then
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
        --metrics "${OUT}" \
        --per-query "${PER_Q}" \
        --metadata "${METADATA}" \
        --focus-view "$([ -f "${FEATURES}/F9.npy" ] && echo F9 || echo F7)" \
        --control-view BC3_aa \
        --title "F9 Hard-Identity Diagnostics" \
        --output "${REPO_DIR}/phase0/reports/f9_hard_reviewer_diagnostics.md" || true
fi

echo "Done: ${OUT}"
