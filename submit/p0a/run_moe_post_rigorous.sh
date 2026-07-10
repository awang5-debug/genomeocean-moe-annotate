#!/bin/bash
#SBATCH --job-name=p0a_post_rig
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=phase0/logs/p0a_post_rig_%j.out
#SBATCH --error=phase0/logs/p0a_post_rig_%j.err

# Post-eval rigorous reporting (no GPU, no retrieval re-run).
#
# Claim tested: whether diagnostics, stratified tables, and sign-off artifacts
# match recorded metrics with fail-fast behavior (no silent skips).
#
# Usage (existing metrics on LRC):
#   sbatch submit/p0a/run_moe_post_rigorous.sh
#   # or: bash submit/p0a/run_moe_post_rigorous.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"
mkdir -p phase0/logs phase0/reports phase0/retrieval

METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
MOE_HARD_M="${REPO_DIR}/phase0/retrieval/moe_hard_identity_metrics.tsv"
MOE_HARD_PQ="${REPO_DIR}/phase0/retrieval/moe_hard_identity_per_query.tsv"
HARD_M="${MOE_HARD_M}"
HARD_PQ="${MOE_HARD_PQ}"
F9_M="${REPO_DIR}/phase0/retrieval/f9_hard_identity_metrics.tsv"
F9_PQ="${REPO_DIR}/phase0/retrieval/f9_hard_identity_per_query.tsv"
HYB_M="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_metrics.tsv"
HYB_PQ="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_per_query.tsv"
NATIVE_M="${REPO_DIR}/phase0/retrieval/moe_native_metrics.tsv"

for f in "${METADATA}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done
[ -f "${HARD_M}" ] || HARD_M="${F9_M}"
[ -f "${HARD_PQ}" ] || HARD_PQ="${F9_PQ}"

[ -f "${HARD_M}" ] || { echo "ERROR: need moe_hard_identity or f9_hard_identity metrics" >&2; exit 1; }
[ -f "${HARD_PQ}" ] || { echo "ERROR: need matching per-query TSV" >&2; exit 1; }

echo "Using hard metrics: ${HARD_M}"
echo "Using per-query:    ${HARD_PQ}"

echo ">>> F1–F7 reviewer diagnostics (F7 vs BC3_aa; F7 vs F2)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
    --metrics "${HARD_M}" \
    --per-query "${HARD_PQ}" \
    --metadata "${METADATA}" \
    --focus-view F7 \
    --control-view BC3_aa \
    --secondary-view F2 \
    --title "F1–F7 Reviewer Diagnostics" \
    --fail-on-empty \
    --output "${REPO_DIR}/phase0/reports/f1f7_reviewer_diagnostics.md"

echo ">>> F1–F7 rigorous summary"
if [ -f "${NATIVE_M}" ]; then
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/21_f1f7_rigorous_summary.py" \
        --native-metrics "${NATIVE_M}" \
        --hard-metrics "${HARD_M}" \
        --diag-md "${REPO_DIR}/phase0/reports/f1f7_reviewer_diagnostics.md" \
        --output "${REPO_DIR}/phase0/reports/f1f7_rigorous_summary.md"
else
    echo "WARN: ${NATIVE_M} missing — skipping rigorous summary (native eval not run)" >&2
fi

if [ -f "${F9_M}" ] && [ -f "${F9_PQ}" ]; then
    echo ">>> F9 hard-identity diagnostics"
    FOCUS=F7
    [ -f "${REPO_DIR}/phase0/features/F9.npy" ] && FOCUS=F9
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
        --metrics "${F9_M}" \
        --per-query "${F9_PQ}" \
        --metadata "${METADATA}" \
        --focus-view "${FOCUS}" \
        --control-view BC3_aa \
        --secondary-view F7 \
        --title "F9 Hard-Identity Diagnostics" \
        --fail-on-empty \
        --output "${REPO_DIR}/phase0/reports/f9_hard_reviewer_diagnostics.md"
else
    echo "INFO: F9 hard metrics absent — skipping F9 diagnostics"
fi

echo ">>> Stratified broad-label retrieval (leave_genus | hard)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/22_stratified_broad_retrieval.py" \
    --per-query "${HARD_PQ}" \
    --split-policy leave_genus \
    --identity hard \
    --identity very_hard \
    --views F7,F2,BC3_aa \
    --min-queries 50 \
    --exclude-label mixed-ambiguous \
    --output-tsv "${REPO_DIR}/phase0/retrieval/stratified_broad_retrieval.tsv" \
    --output-md "${REPO_DIR}/phase0/reports/stratified_broad_retrieval.md" \
    --fail-on-empty

echo ">>> Stratified (excluding mixed-ambiguous + hypothetical-uncharacterized)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/22_stratified_broad_retrieval.py" \
    --per-query "${HARD_PQ}" \
    --split-policy leave_genus \
    --identity hard \
    --views F7,BC3_aa \
    --min-queries 50 \
    --exclude-label mixed-ambiguous \
    --exclude-label hypothetical-uncharacterized \
    --output-tsv "${REPO_DIR}/phase0/retrieval/stratified_broad_defined.tsv" \
    --output-md "${REPO_DIR}/phase0/reports/stratified_broad_defined.md" \
    --fail-on-empty

if [ -f "${HYB_M}" ] && [ -f "${HYB_PQ}" ]; then
    echo ">>> Hybrid fusion diagnostics (F7+BC3_aa vs BC3_aa)"
    CONTROL_PQ="${MOE_HARD_PQ}"
    [ -f "${CONTROL_PQ}" ] || CONTROL_PQ="${HARD_PQ}"
    HYB_ARGS=(
        --metrics "${HYB_M}"
        --per-query "${HYB_PQ}"
        --metadata "${METADATA}"
        --focus-view HYBRID_F7_BC3_aa
        --control-view BC3_aa
        --title "Hybrid F7+BC3_aa Diagnostics"
        --fail-on-empty
        --output "${REPO_DIR}/phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md"
    )
    if [ -f "${CONTROL_PQ}" ]; then
        HYB_ARGS+=(--control-per-query "${CONTROL_PQ}")
    else
        echo "ERROR: need BC3_aa per-query for hybrid control (moe_hard or f9_hard)" >&2
        exit 1
    fi
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" "${HYB_ARGS[@]}"
else
    echo "INFO: hybrid metrics/per-query absent — run hybrid sweeps first" >&2
fi

echo ">>> Milestone sign-off"
SIGNOFF_HARD="${MOE_HARD_M}"
[ -f "${SIGNOFF_HARD}" ] || SIGNOFF_HARD="${HARD_M}"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/24_phase0_milestone_signoff.py" \
    --hard-metrics "${SIGNOFF_HARD}" \
    --f9-hard-metrics "${F9_M}" \
    --hybrid-metrics "${HYB_M}" \
    --hybrid-diag "${REPO_DIR}/phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md" \
    --hybrid-per-query "${HYB_PQ}" \
    --control-per-query "${MOE_HARD_PQ}" \
    --f1f7-diag "${REPO_DIR}/phase0/reports/f1f7_reviewer_diagnostics.md" \
    --f9-diag "${REPO_DIR}/phase0/reports/f9_hard_reviewer_diagnostics.md" \
    --stratified-md "${REPO_DIR}/phase0/reports/stratified_broad_retrieval.md" \
    --output "${REPO_DIR}/phase0/reports/phase0_milestone_signoff.md"

echo ""
echo "Post-rigorous reporting complete."
echo "  phase0/reports/f1f7_reviewer_diagnostics.md"
echo "  phase0/reports/f1f7_rigorous_summary.md"
echo "  phase0/reports/stratified_broad_retrieval.md"
echo "  phase0/reports/phase0_milestone_signoff.md"
[ -f "${REPO_DIR}/phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md" ] && \
    echo "  phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md"
