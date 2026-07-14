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

if [ "${SPLIT}" = "leave_genus" ]; then
    ATLAS_MEMBERS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
elif [ "${SPLIT}" = "leave_genome" ]; then
    ATLAS_MEMBERS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genome_members.tsv"
else
    ATLAS_MEMBERS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
fi
if [ ! -f "${ATLAS_MEMBERS}" ]; then
    echo "ERROR: missing atlas members: ${ATLAS_MEMBERS}" >&2
    exit 1
fi

echo ">>> family labels (prefer HMMER; GFF Pfam is empty on this panel)"
HMMER_LABELS="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
GFF_LABELS="${REPO_DIR}/phase0/labels/family_labels.tsv"
FAMILY_LABELS="${FAMILY_LABELS:-}"
if [ -z "${FAMILY_LABELS}" ]; then
    if [ -f "${HMMER_LABELS}" ]; then
        FAMILY_LABELS="${HMMER_LABELS}"
    else
        FAMILY_LABELS="${GFF_LABELS}"
        "${PYTHON}" "${REPO_DIR}/phase0/p0a/04_assign_family_labels.py" \
            --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
            --no-patch-metadata
    fi
fi
echo "family labels: ${FAMILY_LABELS}"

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
    --atlas-members "${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv" \
    --split-policy random \
    --query-split calibration \
    --identity medium \
    --family-labels "${FAMILY_LABELS}" \
    --output "${CAL_OUT}"

echo ">>> calibrate"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/13_calibrate_annotator.py" \
    --annotations "${CAL_OUT}" \
    --feature-view "${MOE_VIEW}"

echo ">>> query-split annotator v2"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
    --feature-view "${MOE_VIEW}" \
    --annotator-version 2 \
    --atlas-members "${ATLAS_MEMBERS}" \
    --split-policy "${SPLIT}" \
    --query-split "${QUERY_SPLIT}" \
    --identity "${IDENTITY}" \
    --family-labels "${FAMILY_LABELS}" \
    --output "${OUT}"

echo "Done: ${OUT}"
