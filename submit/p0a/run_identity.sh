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
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_DIR}"
mkdir -p phase0/logs
source "${REPO_DIR}/phase0/p0a/env.sh"

echo "Job started: $(date -u +%FT%TZ)"
bash "${REPO_DIR}/phase0/p0a/run_p0a.sh" --steps identity
echo "Job finished: $(date -u +%FT%TZ)"
