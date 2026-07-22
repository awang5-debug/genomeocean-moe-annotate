#!/bin/bash
#SBATCH --job-name=p0a_remote_id
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=24:00:00
#SBATCH --output=phase0/logs/p0a_join_remote_identity_%j.out
#SBATCH --error=phase0/logs/p0a_join_remote_identity_%j.err

# Join max_atlas_identity onto confirmation DIAMOND predictions.
# Then re-seal B with FORCE_REBIND=1 (bind + stitch + evaluate + 66).
#
#   sbatch submit/p0a/run_join_remote_identity.sh
#   # or after this job:
#   FORCE_REBIND=1 sbatch submit/p0a/run_diamond_bc3_confirm_seal.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
# shellcheck source=/dev/null
source "${REPO_DIR}/phase0/p0a/env.sh"

mkdir -p phase0/logs phase0/.scratch/remote_identity_confirm

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
FAA="${CDS_DIR}/protein_sequences.faa"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
META="${CDS_DIR}/cds_metadata.tsv"
ATLAS="${PHASE2_ATLAS_MEMBERS:-${REPO_DIR}/phase0/atlas/phase2_development_atlas_members.tsv}"
RAW="${PHASE2_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions.tsv}"
WORK="${REPO_DIR}/phase0/.scratch/remote_identity_confirm"
THREADS="${PHASE0_THREADS:-${SLURM_CPUS_PER_TASK:-32}}"

require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }

require_file "${FAA}"
require_file "${META}"
require_file "${PANEL}"
require_file "${RAW}"

if [ ! -f "${ATLAS}" ]; then
  echo "=== build development atlas members ==="
  mkdir -p "$(dirname "${ATLAS}")"
  "${PYTHON}" phase0/p0a/60_build_phase2_atlas_members.py \
    --panel "${PANEL}" \
    --metadata "${META}" \
    --role development \
    --output "${ATLAS}"
fi
require_file "${ATLAS}"

echo "=== join remote identity onto ${RAW} ==="
BACKUP="${RAW}.pre_remote_identity.bak.tsv"
cp -f "${RAW}" "${BACKUP}"
"${PYTHON}" phase0/p0a/68_join_remote_identity.py \
  --predictions "${BACKUP}" \
  --atlas-members "${ATLAS}" \
  --protein-faa "${FAA}" \
  --work-dir "${WORK}" \
  --threads "${THREADS}" \
  --max-seqs "${REMOTE_MAX_SEQS:-300}" \
  --min-hit-rate "${REMOTE_MIN_HIT_RATE:-0.0}" \
  --output "${RAW}" \
  ${PIDENT_M8:+--pident-m8 "${PIDENT_M8}"}

echo "=== remote identity joined; FORCE_REBIND=1 seal next ==="
ls -lh "${RAW}" "${RAW}.remote_identity.provenance.json" \
  "${BACKUP}" || true
echo "BANNER: run FORCE_REBIND=1 sbatch submit/p0a/run_diamond_bc3_confirm_seal.sh"
