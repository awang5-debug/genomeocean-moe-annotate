#!/bin/bash
#SBATCH --job-name=p0a_moe_smoke
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_moe_smoke_%j.out
#SBATCH --error=phase0/logs/p0a_moe_smoke_%j.err

# P0-A MoE routing smoke test (Plan §28): 120 entities → F1 fingerprints.
#
# Prerequisites:
#   - P0-A CPU pipeline finished (cds_metadata.tsv, genomes on disk)
#   - NeMo container + MoE checkpoint accessible on LRC
#
# Usage:
#   cd $REPO_DIR
#   export MOE_CHECKPOINT=/path/to/step=49999
#   export NEMO_SIF=$REPO_DIR/nemo_25.09.sif   # or your copy
#   sbatch submit/p0a/run_moe_smoke.sh
#
# Override partition if needed:
#   sbatch --partition=es2 --gres=gpu:H100:1 submit/p0a/run_moe_smoke.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"

mkdir -p "${REPO_DIR}/phase0/logs" "${REPO_DIR}/phase0/data" \
         "${REPO_DIR}/phase0/features/smoke"

MODEL_NAME="${MOE_MODEL_NAME:-moe_upcycled_smoke}"
SUBSET_TSV="${REPO_DIR}/phase0/data/smoke_subset.tsv"
ROUTING_DIR="${REPO_DIR}/phase0/features/smoke/routing_raw"
GENOMES_DIR="${REPO_DIR}/phase0/genomes/fasta"
GFF_DIR="${REPO_DIR}/phase0/genomes/gff3"
METADATA="${REPO_DIR}/phase0/cds/cds_metadata.tsv"

source "${REPO_DIR}/phase0/p0a/env.sh"
# shellcheck source=../lib/moe_env.sh
source "${REPO_DIR}/submit/lib/moe_env.sh"

echo "Job started: $(date -u +%FT%TZ)"
echo "REPO_DIR:       ${REPO_DIR}"
echo "Host:           $(hostname)"
echo "MOE_CHECKPOINT: ${MOE_CHECKPOINT}"
echo "NEMO_SIF:       ${NEMO_SIF}"

# Step 1: CPU — select 100 CDS + 20 tRNA/rRNA (stdlib)
echo ">>> Step 1: select smoke subset"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_select_smoke_subset.py" \
    --metadata "${METADATA}" \
    --gff_dir "${GFF_DIR}" \
    --output "${SUBSET_TSV}"

if [ ! -f "${SUBSET_TSV}" ]; then
    echo "ERROR: smoke subset not created: ${SUBSET_TSV}" >&2
    exit 1
fi

# Step 2: GPU — routing fingerprints (NeMo container)
if [ ! -f "${NEMO_SIF}" ]; then
    echo "ERROR: NeMo container not found: ${NEMO_SIF}" >&2
    echo "  Copy nemo_25.09.sif or set NEMO_SIF to your path." >&2
    exit 1
fi
if [ ! -d "${MOE_CHECKPOINT}" ]; then
    echo "ERROR: MoE checkpoint not found: ${MOE_CHECKPOINT}" >&2
    echo "  Set MOE_CHECKPOINT to your LRC checkpoint path." >&2
    exit 1
fi

mkdir -p "${ROUTING_DIR}"

echo ">>> Step 2: extract routing fingerprints (GPU)"
srun apptainer exec --nv \
    --bind /global/scratch/users \
    --bind "${REPO_DIR}:${REPO_DIR}" \
    "${NEMO_SIF}" \
    python "${REPO_DIR}/eval/eval_routing_fingerprint.py" \
        --checkpoint "${MOE_CHECKPOINT}" \
        --config "${MOE_CONFIG}" \
        --genomes-dir "${GENOMES_DIR}" \
        --gff-dir "${GFF_DIR}" \
        --output-dir "${ROUTING_DIR}" \
        --model-name "${MODEL_NAME}" \
        --strand-correct \
        --subset-tsv "${SUBSET_TSV}"

# Step 3: CPU — package as schema F1
echo ">>> Step 3: package F1 smoke arrays"
"${PYTHON}" -c "import numpy" 2>/dev/null || {
    echo "ERROR: numpy required for 07_package_f1_smoke.py" >&2
    exit 1
}
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_package_f1_smoke.py" \
    --subset "${SUBSET_TSV}" \
    --routing_dir "${ROUTING_DIR}" \
    --model_name "${MODEL_NAME}" \
    --checkpoint "${MOE_CHECKPOINT}"

echo "Job finished: $(date -u +%FT%TZ)"
echo "Outputs:"
echo "  ${SUBSET_TSV}"
echo "  ${ROUTING_DIR}/${MODEL_NAME}_fingerprints.npz"
echo "  ${REPO_DIR}/phase0/features/smoke/F1.npy"
echo "  ${REPO_DIR}/phase0/features/smoke/feature_manifest.json"
