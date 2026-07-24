#!/bin/bash
#SBATCH --job-name=p0a_phase2_hmmer_resume
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=48G
#SBATCH --time=48:00:00
#SBATCH --output=phase0/logs/p0a_phase2_hmmer_resume_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_hmmer_resume_%j.err

# Resume Phase2 HMMER on remaining.faa after a TIMEOUT salvage.
# Prerequisites on LRC:
#   phase0/.scratch/hmmer_phase2_resume/remaining.faa
#   phase0/.scratch/hmmer_phase2_resume/pfam.partial.domtblout
#
#   sbatch submit/p0a/run_phase2_hmmer_resume.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

export PATH="${HOME}/bin:${PATH}"

RESUME_DIR="${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume"
DB="${PFAM_HMM:-${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm}"
Q="${RESUME_DIR}/remaining.faa"
O="${RESUME_DIR}/pfam.remaining.domtblout"
CPUS="${SLURM_CPUS_PER_TASK:-16}"

mkdir -p phase0/logs "${RESUME_DIR}"

[[ -f "${Q}" ]] || { echo "ERROR: missing ${Q}" >&2; exit 1; }
[[ -f "${DB}" ]] || { echo "ERROR: missing ${DB}" >&2; exit 1; }
command -v hmmscan >/dev/null 2>&1 || { echo "ERROR: hmmscan not in PATH" >&2; exit 1; }

echo "start=$(date -Is)"
echo "remaining=$(grep -c '^>' "${Q}")"
echo "db=${DB}"
echo "out=${O}"
echo "cpus=${CPUS}"

hmmscan \
  --domtblout "${O}" \
  --cpu "${CPUS}" \
  --noali \
  --notextw \
  -E 1e-5 \
  "${DB}" \
  "${Q}"

echo "done=$(date -Is)"
ls -lh "${O}"
