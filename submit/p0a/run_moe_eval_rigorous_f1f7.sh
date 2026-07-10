#!/bin/bash
#SBATCH --job-name=p0a_f1f7_rig
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=6:00:00
#SBATCH --output=phase0/logs/p0a_f1f7_rig_%j.out
#SBATCH --error=phase0/logs/p0a_f1f7_rig_%j.err

# Full re-eval + diagnostics (expensive). Prefer post-processing only:
#   bash submit/p0a/run_moe_post_rigorous.sh
#   # or: sbatch submit/p0a/run_moe_post_rigorous.sh
#
# This script re-runs native + hard eval then diagnostics — use only if metrics are stale.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"

echo ">>> Run MoE-native F1–F7 matrix"
bash "${REPO_DIR}/submit/p0a/run_moe_eval_native.sh"

echo ">>> Run MoE vs baseline hard-identity comparisons"
bash "${REPO_DIR}/submit/p0a/run_moe_eval_hard_identity.sh"

echo ">>> Reviewer diagnostics (F7 vs BC3_aa)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/20_f9_reviewer_diagnostics.py" \
  --metrics "${REPO_DIR}/phase0/retrieval/moe_hard_identity_metrics.tsv" \
  --per-query "${REPO_DIR}/phase0/retrieval/moe_hard_identity_per_query.tsv" \
  --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
  --focus-view F7 \
  --control-view BC3_aa \
  --title "F1–F7 Reviewer Diagnostics" \
  --output "${REPO_DIR}/phase0/reports/f1f7_reviewer_diagnostics.md"

echo ">>> Rigorous summary"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/21_f1f7_rigorous_summary.py" \
  --native-metrics "${REPO_DIR}/phase0/retrieval/moe_native_metrics.tsv" \
  --hard-metrics "${REPO_DIR}/phase0/retrieval/moe_hard_identity_metrics.tsv" \
  --diag-md "${REPO_DIR}/phase0/reports/f1f7_reviewer_diagnostics.md" \
  --output "${REPO_DIR}/phase0/reports/f1f7_rigorous_summary.md"

echo "Done."
