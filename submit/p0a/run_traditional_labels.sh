#!/bin/bash
#SBATCH --job-name=p0a_trad_lbl
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=16G
#SBATCH --time=24:00:00
#SBATCH --output=phase0/logs/p0a_traditional_labels_%j.out
#SBATCH --error=phase0/logs/p0a_traditional_labels_%j.err

# HMMER Pfam: domain architecture (eligible atlas+query) + query family holdout.
#
#   sbatch submit/p0a/run_traditional_labels.sh

# Ensure HMMER is on PATH for batch jobs (user install under ~/bin).
export PATH="${HOME}/bin:${PATH}"

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

if [ ! -f "${REPO_DIR}/phase0/cds/protein_sequences.faa" ]; then
    echo "ERROR: missing phase0/cds/protein_sequences.faa" >&2
    exit 1
fi
if [ ! -f "${PFAM_HMM:-${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm}" ]; then
    echo "ERROR: missing Pfam-A.hmm — set PFAM_HMM or install under phase0/data/pfam/" >&2
    exit 1
fi
if ! command -v hmmscan >/dev/null 2>&1; then
    echo "ERROR: hmmscan not in PATH (expected ~/bin after HMMER install)" >&2
    exit 1
fi

"${PYTHON}" "${REPO_DIR}/phase0/p0a/02_traditional_labels.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --protein-faa "${REPO_DIR}/phase0/cds/protein_sequences.faa" \
    --pfam-hmm "${PFAM_HMM:-${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm}" \
    --cpus "${PHASE0_THREADS:-8}" \
    --architecture-scope eligible \
    --family-scope eligible \
    --architecture-output "${REPO_DIR}/phase0/labels/domain_architecture.tsv" \
    --output "${REPO_DIR}/phase0/labels/family_labels_hmmer.tsv"

echo "Done."
