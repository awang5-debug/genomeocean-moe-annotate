#!/bin/bash
#SBATCH --job-name=p0a_identity
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=32G
#SBATCH --time=1:00:00
#SBATCH --output=phase0/logs/p0a_identity_%j.out
#SBATCH --error=phase0/logs/p0a_identity_%j.err

# MMseqs2 identity clustering only (~3 min for 68k proteins on 16 cores).
#
# Usage:
#   sbatch submit/p0a/run_identity.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}" || exit 1
mkdir -p "${REPO_DIR}/phase0/logs"
source "${REPO_DIR}/phase0/p0a/env.sh"

echo "Job started: $(date -u +%FT%TZ)"
bash "${REPO_DIR}/phase0/p0a/run_p0a.sh" --steps identity
echo "Job finished: $(date -u +%FT%TZ)"
