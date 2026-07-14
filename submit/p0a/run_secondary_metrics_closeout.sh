#!/bin/bash
#SBATCH --job-name=p0a_sec_met
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=04:00:00
#SBATCH --output=phase0/logs/p0a_secondary_metrics_%j.out
#SBATCH --error=phase0/logs/p0a_secondary_metrics_%j.err

# Phase 1 review follow-up (secondary only — does NOT reopen hit@10 gate):
#   1) Re-run broad + family retrieval with precision@10 / MRR columns
#   2) Paired secondary summary vs BC3_aa
#   3) Shuffled-label chance floor (family)
#   4) Annotator Phase 1C precision@coverage report (uses existing or re-run v2)
#
#   sbatch submit/p0a/run_secondary_metrics_closeout.sh
#
# Optional:
#   RUN_ANNOTATE=1 sbatch ...   # also refresh MoE annotator v2 first

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_leave_genus_members.tsv"
HMMER_LABELS="${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"
MET_BROAD="${REPO_DIR}/phase0/retrieval/secondary_broad_metrics.tsv"
PQ_BROAD="${REPO_DIR}/phase0/retrieval/secondary_broad_per_query.tsv"
MET_FAM="${REPO_DIR}/phase0/retrieval/secondary_family_metrics.tsv"
PQ_FAM="${REPO_DIR}/phase0/retrieval/secondary_family_per_query.tsv"

# Prefer mean F7 + best pooling if present + BC3
VIEWS="F7,BC3_aa"
for v in F7_tertile F7_slide_max F7_max F7_meanmax; do
    if [ -f "${REPO_DIR}/phase0/features/${v}.npy" ]; then
        VIEWS="${VIEWS},${v}"
    fi
done

if [ ! -f "${ATLAS}" ]; then
    echo "ERROR: missing ${ATLAS}" >&2
    exit 1
fi

if [ "${RUN_ANNOTATE:-0}" = "1" ]; then
    echo ">>> refresh MoE annotator v2"
    MOE_VIEW=F7 bash "${REPO_DIR}/submit/p0a/run_annotate_moe_v2.sh"
fi

echo ">>> broad secondary retrieval (views=${VIEWS})"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views "${VIEWS}" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field broad \
    --output "${MET_BROAD}" \
    --per-query-output "${PQ_BROAD}"

echo ">>> family secondary retrieval"
FAMILY_LABELS="${FAMILY_LABELS:-${HMMER_LABELS}}"
if [ ! -f "${FAMILY_LABELS}" ]; then
    echo "ERROR: missing ${FAMILY_LABELS}" >&2
    exit 1
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
    --fresh \
    --views "${VIEWS}" \
    --atlas-members "${ATLAS}" \
    --split-policy leave_genus \
    --query-split query \
    --identity hard \
    --label-field family \
    --family-labels "${FAMILY_LABELS}" \
    --output "${MET_FAM}" \
    --per-query-output "${PQ_FAM}"

SECONDARY_VIEW=""
if [ -f "${REPO_DIR}/phase0/features/F7_tertile.npy" ]; then
    SECONDARY_VIEW="F7_tertile"
fi

echo ">>> secondary summary (broad)"
SEC_ARGS=(
    --per-query "${PQ_BROAD}"
    --metrics "${MET_BROAD}"
    --focus-view F7
    --control-view BC3_aa
    --split leave_genus
    --identity hard
    --label-field broad
    --title "Secondary metrics — broad (leave_genus|hard)"
    --fail-on-empty
    --output "${REPO_DIR}/phase0/reports/secondary_retrieval_metrics_broad.md"
)
if [ -n "${SECONDARY_VIEW}" ]; then
    SEC_ARGS+=(--secondary-view "${SECONDARY_VIEW}")
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/27_secondary_retrieval_summary.py" "${SEC_ARGS[@]}"

echo ">>> shuffle baseline (family geometry=BC3_aa)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/29_shuffle_label_baseline.py" \
    --atlas-members "${ATLAS}" \
    --label-field family \
    --family-labels "${FAMILY_LABELS}" \
    --view BC3_aa \
    --identity hard \
    --split-policy leave_genus \
    --n-shuffles 5 \
    --output "${REPO_DIR}/phase0/reports/shuffle_label_baseline_family.md"

SHUF=$("${PYTHON}" -c "import json; print(json.load(open('phase0/reports/shuffle_label_baseline_family.json'))['mean_hit_at_k'])")

echo ">>> secondary summary (family) + shuffle floor=${SHUF}"
SEC_FAM_ARGS=(
    --per-query "${PQ_FAM}"
    --metrics "${MET_FAM}"
    --focus-view F7
    --control-view BC3_aa
    --split leave_genus
    --identity hard
    --label-field family
    --shuffle-hit-rate "${SHUF}"
    --title "Secondary metrics — family/HMMER (leave_genus|hard)"
    --fail-on-empty
    --output "${REPO_DIR}/phase0/reports/secondary_retrieval_metrics_family.md"
)
if [ -n "${SECONDARY_VIEW}" ]; then
    SEC_FAM_ARGS+=(--secondary-view "${SECONDARY_VIEW}")
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/27_secondary_retrieval_summary.py" "${SEC_FAM_ARGS[@]}"

echo ">>> Phase 1C annotator report"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/28_annotator_phase1c_report.py" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --output "${REPO_DIR}/phase0/reports/annotator_phase1c_report.md"

echo "Done."
echo "  ${REPO_DIR}/phase0/reports/secondary_retrieval_metrics_broad.md"
echo "  ${REPO_DIR}/phase0/reports/secondary_retrieval_metrics_family.md"
echo "  ${REPO_DIR}/phase0/reports/shuffle_label_baseline_family.md"
echo "  ${REPO_DIR}/phase0/reports/annotator_phase1c_report.md"
