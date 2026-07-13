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

if [ "${TIER}" = "hmmer" ]; then
    ARCH="${REPO_DIR}/phase0/labels/domain_architecture.tsv"
    if [ ! -f "${ARCH}" ]; then
        echo "ERROR: missing ${ARCH} — run run_traditional_labels.sh first" >&2
        exit 1
    fi
fi

"${PYTHON}" "${REPO_DIR}/phase0/p0a/04b_assign_multidomain_labels.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --tier "${TIER}" \
    --output "${REPO_DIR}/phase0/labels/multidomain_labels.tsv" \
    --coverage-report "${REPO_DIR}/phase0/reports/multidomain_label_coverage.md"

# Fail fast: Pfam-based eligibility must yield a usable query pool.
N_ELIG=$("${PYTHON}" -c "
import csv
n=0
with open('phase0/labels/multidomain_labels.tsv') as f:
    for r in csv.DictReader(f, delimiter='\t'):
        if r.get('evaluation_eligible')=='True':
            n+=1
print(n)
")
if [ "${N_ELIG}" -lt 100 ]; then
    echo "ERROR: only ${N_ELIG} eval-eligible multidomain CDS (need >=100)" >&2
    echo "  Check architecture_class=multi_distinct and >=2 distinct Pfams" >&2
    exit 1
fi
echo "multidomain eval-eligible: ${N_ELIG}"

echo "Done tier=${TIER}."
