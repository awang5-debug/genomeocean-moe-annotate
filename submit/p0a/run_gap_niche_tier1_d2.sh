#!/bin/bash
#SBATCH --job-name=p0a_gap_t1d2
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_gap_tier1_d2_%j.out
#SBATCH --error=phase0/logs/p0a_gap_tier1_d2_%j.err

# Re-emit A report (full Q2/Q3/Q4) + Tier 1 / D2 follow-up; sync copies to team_reviews/artifacts.
#
#   sbatch submit/p0a/run_gap_niche_tier1_d2.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
mkdir -p "${REPO_DIR}/phase0/logs" "${REPO_DIR}/phase0/reports" "${REPO_DIR}/team_reviews/artifacts"
source "${REPO_DIR}/phase0/p0a/env.sh"

echo "host=$(hostname) job=${SLURM_JOB_ID:-local} python=${PYTHON}"

# 1) Refresh A with full MD (length means, Q2, GC, Q4)
"${PYTHON}" -u "${REPO_DIR}/phase0/p0a/56_gap_niche_enrichment.py"

# 2) Tier 1 + D2 + confounder strata; sync to team_reviews/artifacts
"${PYTHON}" -u "${REPO_DIR}/phase0/p0a/62_gap_niche_tier1_d2.py" \
  --sync-team-reviews "${REPO_DIR}/team_reviews/artifacts"

echo "A report: ${REPO_DIR}/phase0/reports/gap_niche_enrichment.md"
echo "Tier1/D2: ${REPO_DIR}/phase0/reports/gap_niche_tier1_d2.md"
echo "Synced: ${REPO_DIR}/team_reviews/artifacts/"
