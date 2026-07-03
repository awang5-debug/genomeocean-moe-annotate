#!/bin/bash
#SBATCH --job-name=p0a_eval
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=2:00:00
#SBATCH --output=phase0/logs/p0a_eval_%j.out
#SBATCH --error=phase0/logs/p0a_eval_%j.err

# Atlas build + retrieval eval + report (CPU only).
#
# Usage (login node):
#   cd $REPO_DIR
#   bash submit/p0a/run_eval.sh
#
# Usage (Slurm):
#   sbatch submit/p0a/run_eval.sh
#
# Prerequisites on LRC:
#   - phase0/cds/cds_metadata.tsv, cds_vectors.npz
#   - phase0/features/F2.npy
#   - python + numpy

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

for f in \
    phase0/cds/cds_metadata.tsv \
    phase0/cds/cds_vectors.npz \
    phase0/features/F2.npy
do
    if [ ! -f "${REPO_DIR}/${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done
if [ ! -f "${REPO_DIR}/phase0/data/broad_label_rules.yaml" ] \
    && [ ! -f "${REPO_DIR}/phase0/data/broad_label_rules.json" ]; then
    echo "ERROR: missing broad_label_rules.yaml or .json" >&2
    exit 1
fi

echo ">>> broad labels"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/03_assign_broad_labels.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --rules "${REPO_DIR}/phase0/data/broad_label_rules.yaml"

echo ">>> atlas build (A1)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --features "${REPO_DIR}/phase0/features/F2.npy" \
    --atlas-id A1 \
    --split-policy random \
    --output-dir "${REPO_DIR}/phase0/atlas"

echo ">>> retrieval (MoE F1/F2 vs composition baselines, broad@k)"
F1_ARGS=()
if [ -f "${REPO_DIR}/phase0/features/F1.npy" ]; then
    F1_ARGS=(--f1 "${REPO_DIR}/phase0/features/F1.npy")
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --vectors "${REPO_DIR}/phase0/cds/cds_vectors.npz" \
    --f2 "${REPO_DIR}/phase0/features/F2.npy" \
    "${F1_ARGS[@]}" \
    --atlas-members "${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv" \
    --label-field broad \
    --fresh

echo ">>> report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/09_metrics.py" \
    --input "${REPO_DIR}/phase0/retrieval/retrieval_metrics.tsv" \
    --output "${REPO_DIR}/phase0/reports/retrieval_report.md"

echo ""
echo "Done."
echo "  Metrics: phase0/retrieval/retrieval_metrics.tsv"
echo "  Report:  phase0/reports/retrieval_report.md"
