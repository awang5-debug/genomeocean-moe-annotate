#!/bin/bash
#SBATCH --job-name=p0a_ann_v2
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
#SBATCH --output=phase0/logs/p0a_annotate_moe_v2_%j.out
#SBATCH --error=phase0/logs/p0a_annotate_moe_v2_%j.err

# MoE annotator v2: broad + family, calibration abstain, F10 entropy penalty.
#
#   MOE_VIEW=F7 sbatch submit/p0a/run_annotate_moe_v2.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

MOE_VIEW="${MOE_VIEW:-F7}"
SPLIT="${SPLIT_POLICY:-leave_genus}"
IDENTITY="${IDENTITY:-hard}"
QUERY_SPLIT="${QUERY_SPLIT:-query}"

echo ">>> family labels (GFF Pfam tier-1)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/04_assign_family_labels.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv"

if [ ! -f "${REPO_DIR}/phase0/features/F10.npy" ]; then
    echo ">>> F10 from F1/F3"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f10.py"
fi

OUT="${REPO_DIR}/phase0/annotations/query_moe_v2_${MOE_VIEW}.tsv"
CAL_OUT="${REPO_DIR}/phase0/annotations/query_moe_v2_calibration_${MOE_VIEW}.tsv"

echo ">>> calibration-split annotator (fit thresholds)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --feature-view "${MOE_VIEW}" \
    --annotator-version 2 \
    --split-policy random \
    --query-split calibration \
    --identity medium \
    --output "${CAL_OUT}"

echo ">>> calibrate"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/13_calibrate_annotator.py" \
    --annotations "${CAL_OUT}" \
    --feature-view "${MOE_VIEW}"

echo ">>> query-split annotator v2"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --feature-view "${MOE_VIEW}" \
    --annotator-version 2 \
    --split-policy "${SPLIT}" \
    --query-split "${QUERY_SPLIT}" \
    --identity "${IDENTITY}" \
    --output "${OUT}"

echo "Done: ${OUT}"
