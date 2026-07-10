#!/bin/bash
#SBATCH --job-name=p0a_md_lbl
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --output=phase0/logs/p0a_multidomain_labels_%j.out
#SBATCH --error=phase0/logs/p0a_multidomain_labels_%j.err

# Multi-domain composite labels (tier-1 GFF dev + tier-2 HMMER when available).
#
#   sbatch submit/p0a/run_multidomain_labels.sh
#   TIER=hmmer sbatch submit/p0a/run_multidomain_labels.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

TIER="${TIER:-gff}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/04b_assign_multidomain_labels.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --tier "${TIER}" \
    --output "${REPO_DIR}/phase0/labels/multidomain_labels.tsv" \
    --coverage-report "${REPO_DIR}/phase0/reports/multidomain_label_coverage.md"

echo "Done tier=${TIER}."
