#!/bin/bash
#SBATCH --job-name=p0a_validate_p0
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=phase0/logs/p0a_validate_p0_%j.out
#SBATCH --error=phase0/logs/p0a_validate_p0_%j.err

# Validation audit using current Phase 0 metric paths (native + hybrid sweeps).

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/reports

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
SWEEP="${REPO_DIR}/phase0/retrieval/moe_native_metrics.tsv"
HYBRID="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_metrics.tsv"

for f in "${METADATA}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
if [ ! -f "${SWEEP}" ]; then
    echo "ERROR: missing ${SWEEP}" >&2
    exit 1
fi
if [ ! -f "${HYBRID}" ]; then
    echo "ERROR: missing ${HYBRID} — run hybrid sweeps first" >&2
    exit 1
fi

echo ">>> validation audit (Phase 0 paths)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/16_validate_results.py" \
    --metadata "${METADATA}" \
    --sweep-metrics "${SWEEP}" \
    --hybrid-metrics "${HYBRID}" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --output "${REPO_DIR}/phase0/reports/validation_report.md"

echo "Done: phase0/reports/validation_report.md"
