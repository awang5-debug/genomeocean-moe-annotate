#!/bin/bash
#SBATCH --job-name=p0a_overnight
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH --output=phase0/logs/p0a_overnight_%j.out
#SBATCH --error=phase0/logs/p0a_overnight_%j.err

# Overnight prototype batch (MoE + hybrid retrieval + annotator + top-k export).
#
# Goals:
#   - Compare hybrid fusion combos (F2+composition, F1+F2) on random + leave-genus
#   - Run kNN broad-label annotator (F2, BC3_aa, hybrid)
#   - Export retrieval_topk tables for error review
#   - Write overnight_summary.md and refresh gold archive
#
# Usage:
#   sbatch submit/p0a/run_overnight.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/annotations phase0/retrieval phase0/reports phase0/archive

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
VECTORS="${REPO_DIR}/phase0/cds/cds_vectors.npz"
F2="${REPO_DIR}/phase0/features/F2.npy"
F1="${REPO_DIR}/phase0/features/F1.npy"
ATLAS="${REPO_DIR}/phase0/atlas/atlas_A1_members.tsv"
HYBRID_ALL="${REPO_DIR}/phase0/retrieval/hybrid_metrics_all.tsv"
RULES_YAML="${REPO_DIR}/phase0/data/broad_label_rules.yaml"
RULES_JSON="${REPO_DIR}/phase0/data/broad_label_rules.json"

RULES="${RULES_YAML}"
if [ ! -f "${RULES}" ]; then
    RULES="${RULES_JSON}"
fi

for f in "${METADATA}" "${VECTORS}" "${F2}" "${ATLAS}" "${RULES}"; do
    if [ ! -f "${f}" ]; then
        echo "ERROR: missing ${f}" >&2
        exit 1
    fi
done
if [ ! -f "${RULES_YAML}" ] && [ ! -f "${RULES_JSON}" ]; then
    echo "ERROR: missing broad_label_rules.yaml or .json" >&2
    exit 1
fi
if [ -z "${PYTHON:-}" ] || ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "ERROR: PYTHON not set" >&2
    exit 1
fi

F1_ARG=()
FUSE_COMBOS=("F2,BC3_aa" "F2,BC2_codon" "F2,BC4_tetra")
if [ -f "${F1}" ]; then
    F1_ARG=(--f1 "${F1}")
    FUSE_COMBOS+=("F1,F2")
    echo "F1 found — including F1,F2 fusion"
else
    echo "NOTE: F1 not found — skipping F1,F2 fusion"
fi

build_atlas() {
    local policy="$1"
    echo ">>> atlas build (${policy})"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/06_atlas_build.py" \
        --metadata "${METADATA}" \
        --features "${F2}" \
        --atlas-id A1 \
        --split-policy "${policy}" \
        --output-dir "${REPO_DIR}/phase0/atlas"
    if [ ! -f "${ATLAS}" ]; then
        echo "ERROR: atlas build did not create ${ATLAS}" >&2
        exit 1
    fi
}

run_hybrid_eval() {
    local split_policy="$1"
    local label_field="$2"
    local fuse_views="$3"
    local fresh_flag="${4:-}"

    local extra=()
    if [ "${fresh_flag}" = "fresh" ]; then
        extra+=(--fresh)
    fi

    "${PYTHON}" "${REPO_DIR}/phase0/p0a/08_retrieval.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --split-policy "${split_policy}" \
        --query-split query \
        --label-field "${label_field}" \
        --identity medium \
        --skip-single-views \
        --fuse-views "${fuse_views}" \
        --output "${HYBRID_ALL}" \
        "${extra[@]}"
}

echo ">>> broad labels (idempotent)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/03_assign_broad_labels.py" \
    --metadata "${METADATA}" \
    --rules "${RULES}"

echo ">>> hybrid fusion matrix"
HYBRID_FRESH=fresh
build_atlas random
for fuse in "${FUSE_COMBOS[@]}"; do
    echo "---- random | broad | ${fuse}"
    run_hybrid_eval random broad "${fuse}" "${HYBRID_FRESH}"
    HYBRID_FRESH=
    echo "---- random | genus | ${fuse}"
    run_hybrid_eval random genus "${fuse}"
done

build_atlas leave_genus
for fuse in "${FUSE_COMBOS[@]}"; do
    echo "---- leave_genus | broad | ${fuse}"
    run_hybrid_eval leave_genus broad "${fuse}"
    echo "---- leave_genus | genus | ${fuse}"
    run_hybrid_eval leave_genus genus "${fuse}"
done

echo ">>> kNN annotators (random split, medium identity)"
build_atlas random

run_annotator() {
    local view="$1"
    local out="$2"
    echo "---- annotate ${view} -> ${out}"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/12_annotate_queries.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --feature-view "${view}" \
        --output "${out}"
}

run_annotator F2 "${REPO_DIR}/phase0/annotations/query_broad_F2.tsv"
run_annotator BC3_aa "${REPO_DIR}/phase0/annotations/query_broad_BC3_aa.tsv"
if [ -f "${F1}" ]; then
    run_annotator F1 "${REPO_DIR}/phase0/annotations/query_broad_F1.tsv"
fi
run_annotator "fuse:F2,BC3_aa" "${REPO_DIR}/phase0/annotations/query_broad_hybrid.tsv"
run_annotator "fuse:F2,BC2_codon" "${REPO_DIR}/phase0/annotations/query_broad_hybrid_bc2.tsv"

echo ">>> retrieval top-k export (subset for review)"
export_topk() {
    local view="$1"
    local out="$2"
    echo "---- topk ${view} -> ${out}"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/14_export_retrieval_topk.py" \
        --metadata "${METADATA}" \
        --vectors "${VECTORS}" \
        --f2 "${F2}" \
        "${F1_ARG[@]+"${F1_ARG[@]}"}" \
        --atlas-members "${ATLAS}" \
        --feature-view "${view}" \
        --max-queries 1500 \
        --output "${out}"
}

export_topk F2 "${REPO_DIR}/phase0/retrieval/retrieval_topk_F2.tsv"
export_topk "fuse:F2,BC3_aa" "${REPO_DIR}/phase0/retrieval/retrieval_topk_hybrid.tsv"

echo ">>> overnight summary report"
SINGLE_METRICS="${REPO_DIR}/phase0/retrieval/retrieval_metrics_sweep.tsv"
SINGLE_ARG=()
if [ -f "${SINGLE_METRICS}" ]; then
    SINGLE_ARG=(--single-metrics "${SINGLE_METRICS}")
elif [ -f "${REPO_DIR}/phase0/retrieval/retrieval_metrics.tsv" ]; then
    SINGLE_ARG=(--single-metrics "${REPO_DIR}/phase0/retrieval/retrieval_metrics.tsv")
fi
"${PYTHON}" "${REPO_DIR}/phase0/p0a/15_overnight_summary.py" \
    --hybrid-metrics "${HYBRID_ALL}" \
    "${SINGLE_ARG[@]+"${SINGLE_ARG[@]}"}" \
    --annotations-dir "${REPO_DIR}/phase0/annotations" \
    --output "${REPO_DIR}/phase0/reports/overnight_summary.md"

echo ">>> refresh gold archive"
bash "${REPO_DIR}/submit/p0a/backup_p0a_bundle.sh"

echo ""
echo "Done."
echo "  Hybrid matrix:   ${HYBRID_ALL}"
echo "  Overnight report: phase0/reports/overnight_summary.md"
echo "  Annotations:     phase0/annotations/query_broad_*.tsv"
echo "  Top-k exports:   phase0/retrieval/retrieval_topk_*.tsv"
