#!/bin/bash
# Finish overnight job after hybrid + annotator steps already completed.
# Usage: sbatch submit/p0a/run_overnight_finish.sh

#SBATCH --job-name=p0a_overnight_finish
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_overnight_finish_%j.out
#SBATCH --error=phase0/logs/p0a_overnight_finish_%j.err

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/retrieval phase0/reports phase0/archive

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
F2="${REPO_DIR}/phase0/features/F2.npy"
F1="${REPO_DIR}/phase0/features/F1.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
HYBRID_ALL="${REPO_DIR}/phase0/retrieval/hybrid_metrics_all.tsv"
ANNOT_DIR="${REPO_DIR}/phase0/annotations"

for f in "${METADATA}" "${VECTORS}" "${F2}" "${ATLAS}" "${HYBRID_ALL}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f} (run overnight hybrid+annotator steps first)" >&2
        exit 1
    fi
done
if ! compgen -G "${ANNOT_DIR}/query_broad_*.tsv" >/dev/null; then
    echo "ERROR: no annotator outputs in ${ANNOT_DIR}" >&2
    exit 1
fi
if [ -z "${PYTHON:-}" ] || ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: PYTHON not set" >&2
    exit 1
fi

F1_ARG=()
if [ -f "${F1}" ]; then
    F1_ARG=(--f1 "${F1}")
fi

export_topk() {
    local view="$1"
    local out="$2"
    echo "---- topk ${view} -> ${out}"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/14_export_retrieval_topk.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --feature-view "${view}" \
        --max-queries 1500 \
        --output "${out}"
}

echo ">>> retrieval top-k export (subset for review)"
export_topk F2 "${REPO_DIR}/phase0/retrieval/retrieval_topk_F2.tsv"
export_topk "fuse:F2,BC3_aa" "${REPO_DIR}/phase0/retrieval/retrieval_topk_hybrid.tsv"

echo ">>> overnight summary report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/15_overnight_summary.py" \
    --hybrid-metrics "${HYBRID_ALL}" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --output "${REPO_DIR}/phase0/reports/overnight_summary.md"

echo ">>> refresh gold archive"
bash "${REPO_DIR}/submit/p0a/backup_p0a_bundle.sh"

echo ""
echo "Done."
echo "  Overnight report: phase0/reports/overnight_summary.md"
