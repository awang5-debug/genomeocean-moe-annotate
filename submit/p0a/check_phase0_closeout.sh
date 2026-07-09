#!/usr/bin/env bash
# Lighter preflight for run_phase0_closeout.sh (CPU-only; no GPU re-extract).
#
# Usage:
#   cd $REPO_DIR
#   bash submit/p0a/check_phase0_closeout.sh

set -euo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "${REPO_DIR}"

fail=0
ok()   { echo "  OK   $*"; }
warn() { echo "  WARN $*"; }
miss() { echo "  FAIL $*"; fail=1; }

echo "=== Phase 0 closeout preflight ==="
echo "REPO_DIR=${REPO_DIR}"
echo ""

source "${REPO_DIR}/phase0/p0a/env.sh"

if [ -z "${PYTHON:-}" ] || ! "${PYTHON}" -c "import numpy" 2>/dev/null; then
    miss "PYTHON with numpy (${PYTHON:-unset})"
else
    ok "PYTHON=${PYTHON}"
fi

for f in \
    submit/p0a/run_phase0_closeout.sh \
    submit/p0a/run_moe_post_rigorous.sh \
    submit/p0a/run_moe_eval_hybrid_sweeps.sh \
    submit/p0a/run_validation_phase0.sh \
    phase0/p0a/20_f9_reviewer_diagnostics.py \
    phase0/p0a/22_stratified_broad_retrieval.py \
    phase0/p0a/24_phase0_milestone_signoff.py; do
    [ -f "${REPO_DIR}/${f}" ] && ok "${f}" || miss "${f}"
done

HARD_M="${REPO_DIR}/phase0/retrieval/moe_hard_identity_metrics.tsv"
HARD_PQ="${REPO_DIR}/phase0/retrieval/moe_hard_identity_per_query.tsv"
HYB_M="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_metrics.tsv"
HYB_PQ="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_per_query.tsv"

for f in phase0/cds/cds_metadata.tsv "${HARD_M}" "${HARD_PQ}"; do
    [ -f "${f}" ] && ok "${f#${REPO_DIR}/}" || miss "${f#${REPO_DIR}/}"
done

if [ -f "${HYB_M}" ] && [ -f "${HYB_PQ}" ]; then
    ok "hybrid metrics + per-query (hybrid step will skip)"
elif [ -f "${HYB_M}" ] && [ ! -f "${HYB_PQ}" ]; then
    warn "hybrid_sweeps_metrics.tsv present but per-query missing — closeout will re-run hybrid"
elif [ ! -f "${HYB_M}" ]; then
    warn "hybrid metrics missing — closeout will submit hybrid sweeps"
fi

[ -f "${REPO_DIR}/phase0/features/F7.npy" ] && ok "F7.npy" || miss "F7.npy"

echo ""
if [ "${fail}" -eq 0 ]; then
    echo "Closeout preflight PASSED"
    echo "  bash submit/p0a/run_phase0_closeout.sh"
else
    echo "Closeout preflight FAILED"
    exit 1
fi
