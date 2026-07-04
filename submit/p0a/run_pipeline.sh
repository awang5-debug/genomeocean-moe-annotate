#!/bin/bash
#SBATCH --job-name=p0a_pipeline
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_pipeline_%j.out
#SBATCH --error=phase0/logs/p0a_pipeline_%j.err

# Run the full P0-A CPU pipeline on LRC (manifest → extract → vectors →
# identity → splits → schema test).
#
# Usage:
#   cd $REPO_DIR
#   sbatch submit/p0a/run_pipeline.sh
#   sbatch submit/p0a/run_pipeline.sh --steps extract,identity,splits
#
# Prerequisites on LRC:
#   - phase0/genomes/fasta/*.fna and phase0/genomes/gff3/*.gff present
#   - mmseqs in PATH (install or symlink to ~/bin)
#   - python 3.9+ with numpy (module load python/3.11 recommended)

set -euo pipefail

# Slurm starts jobs in $SLURM_SUBMIT_DIR (where sbatch was run). Use that as
# the repo root when available — BASH_SOURCE paths are unreliable under sbatch.
if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}" || { echo "ERROR: cannot cd to ${REPO_DIR}" >&2; exit 1; }

mkdir -p "${REPO_DIR}/phase0/logs"

# Forward any extra args (e.g. --steps identity,splits) to run_p0a.sh
EXTRA_ARGS=("$@")

echo "Job started: $(date -u +%FT%TZ)"
echo "REPO_DIR: ${REPO_DIR}"
echo "Host: $(hostname)"
echo "Extra args: ${EXTRA_ARGS[*]:-(none)}"

source "${REPO_DIR}/phase0/p0a/env.sh"

# Tool audit snapshot (informational; JSON to stdout)
bash "${REPO_DIR}/phase0/p0a/audit_tools.sh" --json \
    > "${REPO_DIR}/phase0/data/tools_audit_lrc.json" 2>/dev/null || true

bash "${REPO_DIR}/phase0/p0a/run_p0a.sh" ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}

echo "Job finished: $(date -u +%FT%TZ)"
