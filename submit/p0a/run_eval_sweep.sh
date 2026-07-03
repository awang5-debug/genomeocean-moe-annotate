#!/bin/bash
#SBATCH --job-name=p0a_sweep
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_eval_sweep_%j.out
#SBATCH --error=phase0/logs/p0a_eval_sweep_%j.err

# Full retrieval sweep for team presentation:
#   - split_random + split_leave_genus
#   - label genus + broad
#   - identity easy, medium, hard, very_hard
#
# Usage:
#   cd $REPO_DIR
#   sbatch submit/p0a/run_eval_sweep.sh
#   # or: bash submit/p0a/run_eval_sweep.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"

mkdir -p phase0/logs phase0/atlas phase0/retrieval phase0/reports phase0/labels

source "${REPO_DIR}/phase0/p0a/env.sh"

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
F2="${REPO_DIR}/phase0/features/F2.npy"
F1="${REPO_DIR}/phase0/features/F1.npy"
SWEEP_OUT="${REPO_DIR}/phase0/retrieval/retrieval_metrics_sweep.tsv"
ATLAS_MEMBERS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"

F1_ARGS=()
if [ -f "${F1}" ]; then
    F1_ARGS=(--f1 "${F1}")
    echo "F1 found: ${F1}"
else
    echo "NOTE: F1 not found — sweep will use F2 + baselines only"
fi

for f in "${METADATA}" "${VECTORS}" "${F2}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done
if [ ! -f "${REPO_DIR}/phase0/data/broad_label_rules.yaml" ] \
    && [ ! -f "${REPO_DIR}/phase0/data/broad_label_rules.json" ]; then
    echo "ERROR: missing broad_label_rules.yaml or .json" >&2
    exit 1
fi
if [ -z "${PYTHON:-}" ] || ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: PYTHON not set — source phase0/p0a/env.sh" >&2
    exit 1
fi

COMMON=(
    --metadata "${METADATA}"
    --vectors "${VECTORS}"
    --f2 "${F2}"
    "${F1_ARGS[@]+"${F1_ARGS[@]}"}"
    --atlas-members "${ATLAS_MEMBERS}"
    --output "${SWEEP_OUT}"
    --identity easy --identity medium --identity hard --identity very_hard
)

run_retrieval() {
    local fresh="$1"
    shift
    local extra=()
    if [ "${fresh}" = "fresh" ]; then
        extra+=(--fresh)
    fi
    if [ ! -f "${ATLAS_MEMBERS}" ]; then
        echo "ERROR: missing atlas members ${ATLAS_MEMBERS}" >&2
        exit 1
    fi
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        "${COMMON[@]}" "${extra[@]}" "$@"
}

echo ">>> broad labels (skip if already assigned)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/03_assign_broad_labels.py" \
    --metadata "${METADATA}" \
    --rules "${REPO_DIR}/phase0/data/broad_label_rules.yaml"

echo ">>> [1/4] split_random | genus"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${METADATA}" --features "${F2}" \
    --atlas-id A1 --split-policy random \
    --output-dir "${REPO_DIR}/phase0/atlas"
run_retrieval fresh \
    --split-policy random --query-split query --label-field genus

echo ">>> [2/4] split_random | broad"
run_retrieval append \
    --split-policy random --query-split query --label-field broad

echo ">>> [3/4] split_leave_genus | genus"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${METADATA}" --features "${F2}" \
    --atlas-id A1 --split-policy leave_genus \
    --output-dir "${REPO_DIR}/phase0/atlas"
run_retrieval append \
    --split-policy leave_genus --query-split query --label-field genus

echo ">>> [4/4] split_leave_genus | broad"
run_retrieval append \
    --split-policy leave_genus --query-split query --label-field broad

echo ">>> per-category broad breakdown (medium, random split)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${METADATA}" --features "${F2}" \
    --atlas-id A1 --split-policy random \
    --output-dir "${REPO_DIR}/phase0/atlas"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/11_broad_per_category.py" \
    --metadata "${METADATA}" \
    --vectors "${VECTORS}" \
    --f2 "${F2}" \
    "${F1_ARGS[@]}" \
    --atlas-members "${ATLAS_MEMBERS}"

echo ">>> presentation report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/10_presentation_report.py" \
    --metrics "${SWEEP_OUT}" \
    --provenance "${REPO_DIR}/phase0/labels/broad_label_rules.provenance.json" \
    --per-category "${REPO_DIR}/phase0/retrieval/broad_per_category.tsv" \
    --output "${REPO_DIR}/phase0/reports/presentation_summary.md"

echo ""
echo "Done."
echo "  Sweep metrics:     ${SWEEP_OUT}"
echo "  Per-category:      phase0/retrieval/broad_per_category.tsv"
echo "  Presentation doc:  phase0/reports/presentation_summary.md"
