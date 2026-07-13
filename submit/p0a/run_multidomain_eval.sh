#!/bin/bash
#SBATCH --job-name=p0a_md_eval
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_multidomain_eval_%j.out
#SBATCH --error=phase0/logs/p0a_multidomain_eval_%j.err

# Multi-domain retrieval eval (G-PART-07) + summary report.
#
# Prerequisite chain:
#   run_traditional_labels.sh  (HMMER → domain_architecture.tsv)
#   TIER=hmmer run_multidomain_labels.sh
#   run_moe_merge_features.sh (F7 + pooling views)
#
#   sbatch submit/p0a/run_multidomain_eval.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

if [ ! -f "${REPO_DIR}/phase0/labels/multidomain_labels.tsv" ]; then
    echo "ERROR: run run_multidomain_labels.sh (TIER=hmmer) first" >&2
    exit 1
fi
N_ELIG=$("${PYTHON}" -c "
import csv
n=0
with open('${REPO_DIR}/phase0/labels/multidomain_labels.tsv') as f:
    for r in csv.DictReader(f, delimiter='\t'):
        if r.get('evaluation_eligible')=='True':
            n+=1
print(n)
")
if [ "${N_ELIG}" -lt 100 ]; then
    echo "ERROR: multidomain_labels.tsv has only ${N_ELIG} eval-eligible rows" >&2
    echo "  Re-run TIER=hmmer run_multidomain_labels.sh after pulling latest code" >&2
    exit 1
fi
echo "preflight: ${N_ELIG} eval-eligible multidomain CDS"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
if [ ! -f "${ATLAS}" ]; then
    echo "ERROR: missing ${ATLAS}" >&2
    exit 1
fi
for f in F1.npy F2.npy F7.npy; do
    if [ ! -f "${REPO_DIR}/phase0/features/${f}" ]; then
        echo "ERROR: missing phase0/features/${f} — run merge_features first" >&2
        exit 1
    fi
done
# Soft-require pooling views listed in VIEWS (fail if requested but missing).
IFS=',' read -r -a VIEW_ARR <<< "${VIEWS:-F7,F7_tertile,F7_slide_max,BC3_aa}"
for v in "${VIEW_ARR[@]}"; do
    v="${v// /}"
    if [ "${v}" = "BC3_aa" ]; then
        continue
    fi
    if [ ! -f "${REPO_DIR}/phase0/features/${v}.npy" ]; then
        echo "ERROR: missing phase0/features/${v}.npy (requested in VIEWS)" >&2
        exit 1
    fi
done
if [ ! -f "${REPO_DIR}/phase0/cds/cds_vectors.npz" ]; then
    echo "ERROR: missing cds_vectors.npz (needed for BC3_aa)" >&2
    exit 1
fi

VIEWS="${VIEWS:-F7,F7_tertile,F7_slide_max,BC3_aa}"

"${PYTHON}" "${REPO_DIR}/phase0/p0a/09_multidomain_retrieval.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --multidomain-labels "${REPO_DIR}/phase0/labels/multidomain_labels.tsv" \
    --atlas-members "${ATLAS}" \
    --vectors "${REPO_DIR}/phase0/cds/cds_vectors.npz" \
    --f1 "${REPO_DIR}/phase0/features/F1.npy" \
    --f2 "${REPO_DIR}/phase0/features/F2.npy" \
    --features-dir "${REPO_DIR}/phase0/features" \
    --split-policy leave_genus \
    --identity hard \
    --label-tier hmmer \
    --views "${VIEWS}" \
    --fresh

"${PYTHON}" "${REPO_DIR}/phase0/p0a/26_multidomain_eval_summary.py" \
    --metrics "${REPO_DIR}/phase0/retrieval/multidomain_metrics.tsv" \
    --per-query "${REPO_DIR}/phase0/retrieval/multidomain_per_query.tsv" \
    --coverage "${REPO_DIR}/phase0/reports/multidomain_label_coverage.md" \
    --output "${REPO_DIR}/phase0/reports/multidomain_eval_summary.md"

echo "Done. See phase0/reports/multidomain_eval_summary.md"
