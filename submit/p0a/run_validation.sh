#!/bin/bash
#SBATCH --job-name=p0a_validate
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=phase0/logs/p0a_validate_%j.out
#SBATCH --error=phase0/logs/p0a_validate_%j.err

# Validate overnight + sweep results before Phase 0 decisions.
#
# Usage:
#   sbatch submit/p0a/run_validation.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/reports phase0/retrieval

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
SWEEP="${REPO_DIR}/phase0/retrieval/retrieval_metrics_sweep.tsv"
SINGLE="${REPO_DIR}/phase0/retrieval/retrieval_metrics.tsv"
HYBRID="${REPO_DIR}/phase0/retrieval/hybrid_metrics_all.tsv"
PER_CAT="${REPO_DIR}/phase0/retrieval/broad_per_category_hybrid.tsv"

for f in "${METADATA}" "${HYBRID}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done
if [ ! -f "${SWEEP}" ] && [ ! -f "${SINGLE}" ]; then
    echo "ERROR: need sweep or single metrics TSV" >&2
    exit 1
fi
if [ -z "${PYTHON:-}" ] || ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: PYTHON not set — source phase0/p0a/env.sh" >&2
    exit 1
fi

SWEEP_ARG=(--sweep-metrics "${SWEEP}")
if [ ! -f "${SWEEP}" ]; then
    SWEEP_ARG=(--single-metrics "${SINGLE}")
    echo "NOTE: using ${SINGLE} (sweep file missing)"
fi

PER_CAT_ARG=()
if [ -f "${PER_CAT}" ]; then
    PER_CAT_ARG=(--per-category-hybrid "${PER_CAT}")
fi

echo ">>> validation audit"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/16_validate_results.py" \
    --metadata "${METADATA}" \
    "${SWEEP_ARG[@]}" \
    --hybrid-metrics "${HYBRID}" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    "${PER_CAT_ARG[@]+"${PER_CAT_ARG[@]}"}" \
    --output "${REPO_DIR}/phase0/reports/validation_report.md"

echo ""
echo "Done."
echo "  Report: phase0/reports/validation_report.md"
