#!/bin/bash
#SBATCH --job-name=p0a_val_p1
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=phase0/logs/p0a_validation_phase1_%j.out
#SBATCH --error=phase0/logs/p0a_validation_phase1_%j.err

# Phase 1 validation: annotator v2, family labels, pooling/HMMER status.
#
#   sbatch submit/p0a/run_validation_phase1.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/16_validate_results.py" \
    --phase1 \
    --annotations-v2 "${REPO_DIR}/phase0/annotations/query_moe_v2_F7.tsv" \
    --family-labels "${REPO_DIR}/phase0/labels/family_labels.tsv" \
    --hmmer-labels "${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv" \
    --pooling-metrics "${REPO_DIR}/phase0/retrieval/pooling_ablation_metrics.tsv" \
    --output "${REPO_DIR}/phase0/reports/validation_phase1_report.md"

echo "Done: phase0/reports/validation_phase1_report.md"
