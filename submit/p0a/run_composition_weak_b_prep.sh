#!/bin/bash
#SBATCH --job-name=p0a_cw_bprep
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH --output=phase0/logs/p0a_composition_weak_b_prep_%j.out
#SBATCH --error=phase0/logs/p0a_composition_weak_b_prep_%j.err

# Phase 1B Regime B PREP only: middle 600/900 bp windows + BC3_aa_frag*.
# Does NOT extract MoE F7 on fragments — schedule GPU extract separately
# before confirmatory B eval.
#
#   sbatch submit/p0a/run_composition_weak_b_prep.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

NT="${REPO_DIR}/phase0/cds/cds_sequences.fna"
META="${REPO_DIR}/phase0/cds/cds_metadata.tsv"
if [ ! -f "${NT}" ] || [ ! -f "${META}" ]; then
    echo "ERROR: need ${NT} and ${META}" >&2
    exit 1
fi

"${PYTHON}" "${REPO_DIR}/phase0/p0a/32_build_short_fragments.py" \
    --metadata "${META}" \
    --nt-fasta "${NT}" \
    --lengths 600,900 \
    --out-dir "${REPO_DIR}/phase0/fragments"

echo "Done fragment prep under phase0/fragments/"
echo "NEXT (manual / GPU): extract MoE routing on fragments_*.fna → F7_frag{600,900}.npy"
echo "THEN: implement/run fragment retrieval (queries=frags, atlas=full CDS) before claiming Regime B."
