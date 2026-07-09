#!/usr/bin/env bash
# Phase 0 closeout on LRC (CPU only — no GPU re-extract).
#
# Scientific goal: complete pre-registered Phase B checks (hybrid fusion,
# stratified labels, paired diagnostics) and write milestone sign-off without
# re-running expensive native eval.
#
# Usage:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   git pull origin retrieval-based-pipeline-awang
#   bash submit/p0a/check_phase0_closeout.sh
#   bash submit/p0a/run_phase0_closeout.sh
#
# Prerequisites: F7 features + moe_hard_identity_* from prior overnight.
# Optional: F9 features for F9/hybrid arms.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

echo "=== Phase 0 closeout ==="
echo "REPO_DIR=${REPO_DIR}"
echo "Time: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo ""

echo ">>> preflight"
bash "${REPO_DIR}/submit/p0a/check_phase0_closeout.sh"

HYB_M="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_metrics.tsv"
HYB_PQ="${REPO_DIR}/phase0/retrieval/hybrid_sweeps_per_query.tsv"
HYB_J=""
if [ ! -f "${HYB_M}" ] || [ ! -f "${HYB_PQ}" ]; then
    echo ">>> Submit hybrid sweeps (F7+BC3_aa; F9+BC3_aa if F9.npy present)"
    [ -f "${HYB_M}" ] && echo "    (re-run: per-query missing — needed for paired hybrid test)" >&2
    HYB_J=$(sbatch --parsable submit/p0a/run_moe_eval_hybrid_sweeps.sh)
    echo "    hybrid job: ${HYB_J}"
else
    echo "OK   hybrid metrics + per-query present"
fi

POST_ARGS=()
[ -n "${HYB_J}" ] && POST_ARGS=(--dependency=afterok:${HYB_J})

echo ">>> Submit post-rigorous reporting"
POST=$(sbatch --parsable "${POST_ARGS[@]}" submit/p0a/run_moe_post_rigorous.sh)
echo "    post-rigorous: ${POST}"

echo ">>> Submit validation audit"
VAL=$(sbatch --parsable --dependency=afterok:${POST} submit/p0a/run_validation_phase0.sh)
echo "    validation: ${VAL}"

echo ">>> Submit gold backup"
BAK=$(sbatch --parsable --dependency=afterok:${VAL} \
    --job-name=p0a_closeout_bak \
    --account=pc_jgiga \
    --partition=lr7 \
    --qos=lr_normal \
    --cpus-per-task=2 \
    --mem=8G \
    --time=2:00:00 \
    --output=phase0/logs/p0a_closeout_bak_%j.out \
    --error=phase0/logs/p0a_closeout_bak_%j.err \
    --wrap="cd ${REPO_DIR} && bash submit/p0a/backup_p0a_bundle.sh --with-shards")
echo "    backup: ${BAK}"

cat > phase0/logs/phase0_closeout_jobs.txt <<EOF
submitted_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)
hybrid=${HYB_J:-skipped}
post_rigorous=${POST}
validation=${VAL}
backup=${BAK}
EOF

echo ""
echo "Closeout chain submitted → phase0/logs/phase0_closeout_jobs.txt"
echo ""
echo "When complete, check:"
echo "  cat phase0/reports/phase0_milestone_signoff.md"
echo "  cat phase0/reports/stratified_broad_retrieval.md"
echo "  cat phase0/reports/hybrid_f7_bc3_reviewer_diagnostics.md"
echo "  sacct -j ${BAK} --format=JobID,State,ExitCode,Elapsed"
