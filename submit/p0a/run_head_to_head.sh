#!/bin/bash
#SBATCH --job-name=p0a_head2head
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_head2head_%j.out
#SBATCH --error=phase0/logs/p0a_head2head_%j.err

# Controlled head-to-head: single views + F2,BC3_aa hybrid in one fresh eval.
# Uses --identity medium only. Same atlas build per split policy.
#
# Usage:
#   sbatch submit/p0a/run_head_to_head.sh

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
F2="${REPO_DIR}/phase0/features/F2.npy"
F1="${REPO_DIR}/phase0/features/F1.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
OUT="${REPO_DIR}/phase0/retrieval/head_to_head_metrics.tsv"
PER_CAT="${REPO_DIR}/phase0/retrieval/broad_per_category_hybrid.tsv"

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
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
fi

run_eval() {
    local split_policy="$1"
    local label_field="$2"
    local fresh_flag="$3"

    echo ">>> atlas build (${split_policy})"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${split_policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"
    if [ ! -f "${ATLAS}" ]; then
        echo "ERROR: atlas build did not create ${ATLAS}" >&2
        exit 1
    fi

    local extra=()
    if [ "${fresh_flag}" = "fresh" ]; then
        extra+=(--fresh)
    fi

    echo ">>> retrieval ${split_policy} | ${label_field} (singles + F2,BC3_aa hybrid)"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field "${label_field}" \
        --identity medium \
        --fuse-views "F2,BC3_aa" \
        --output "${OUT}" \
        "${extra[@]}"
}

# One fresh file: random broad → random genus → leave_genus broad → leave_genus genus
run_eval random broad fresh
run_eval random genus append
run_eval leave_genus broad append
run_eval leave_genus genus append

echo ">>> per-category hybrid breakdown (random split, medium)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${METADATA}" \
    --features "${F2}" \
    --atlas-id A1 \
    --split-policy random \
    --output-dir "${REPO_DIR}/phase0/atlas"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/17_per_category_hybrid.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    "${F1_ARG[@]+"${F1_ARG[@]}"}" \
    --atlas-members "${ATLAS}" \
    --output "${PER_CAT}"

echo ">>> validation report (matched singles+hybrid from ${OUT})"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/16_validate_results.py" \
    --metadata "${METADATA}" \
    --sweep-metrics "${OUT}" \
    --hybrid-metrics "${OUT}" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --per-category-hybrid "${PER_CAT}" \
    --output "${REPO_DIR}/phase0/reports/validation_report.md"

echo ""
echo "Done."
echo "  Head-to-head:  ${OUT}"
echo "  Per-category:  ${PER_CAT}"
echo "  Validation:    phase0/reports/validation_report.md"
