#!/bin/bash
#SBATCH --job-name=p0a_phase2_vectors
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=6:00:00
#SBATCH --output=phase0/logs/p0a_phase2_vectors_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_vectors_%j.err

# Build phase2 cds_vectors.npz (includes BC3 aa_composition) from cds_phase2/.
#
#   sbatch submit/p0a/run_phase2_cds_vectors.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
mkdir -p phase0/logs

echo "=== Phase 2 cds_vectors (BC3) ==="
echo "CDS_DIR=${CDS_DIR}"
for f in cds_metadata.tsv cds_sequences.fna protein_sequences.faa; do
  [[ -f "${CDS_DIR}/${f}" ]] || { echo "ERROR: missing ${CDS_DIR}/${f}" >&2; exit 1; }
done

"${PYTHON}" phase0/p0a/01b_compute_cds_vectors.py \
  --input_dir "${CDS_DIR}" \
  --output "${CDS_DIR}/cds_vectors.npz"

ls -lh "${CDS_DIR}/cds_vectors.npz"
"${PYTHON}" - <<PY
import numpy as np
z = np.load("${CDS_DIR}/cds_vectors.npz", allow_pickle=True)
print({k: z[k].shape for k in z.files})
PY
echo "=== done ==="
