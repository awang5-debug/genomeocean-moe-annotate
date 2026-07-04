#!/bin/bash
#SBATCH --job-name=p0a_moe_g
#SBATCH --account=pc_jgiga
#SBATCH --partition=es0
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:GRTX2080TI:1
#SBATCH --mem=64G
#SBATCH --time=3:00:00
#SBATCH --output=phase0/logs/p0a_moe_g_%A_%a.out
#SBATCH --error=phase0/logs/p0a_moe_g_%A_%a.err

# Extract F1 routing fingerprints for ONE genome (array shard).
#
# Usage (array — 20 genomes):
#   sbatch --array=0-19 submit/p0a/run_moe_extract_genome.sh
#
# Usage (single genome):
#   GENOME=ecoli_k12 sbatch --array=0 submit/p0a/run_moe_extract_genome.sh
#
# After all tasks finish:
#   bash submit/p0a/run_moe_merge_f1.sh

#SBATCH --array=0-19

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"
mkdir -p phase0/logs phase0/features/routing_shards

source "${REPO_DIR}/phase0/p0a/env.sh"
# shellcheck source=../lib/moe_env.sh
source "${REPO_DIR}/submit/lib/moe_env.sh"

mapfile -t GENOMES < <(find "${REPO_DIR}/phase0/genomes/fasta" -name '*.fna' -printf '%f\n' | sed 's/\.fna$//' | sort)
N_GENOMES="${#GENOMES[@]}"
if [ "${N_GENOMES}" -eq 0 ]; then
    echo "ERROR: no genomes under phase0/genomes/fasta" >&2
    exit 1
fi

if [ -n "${GENOME:-}" ]; then
    G="${GENOME}"
elif [ -n "${SLURM_ARRAY_TASK_ID:-}" ]; then
    if [ "${SLURM_ARRAY_TASK_ID}" -ge "${N_GENOMES}" ]; then
        echo "ERROR: array task ${SLURM_ARRAY_TASK_ID} >= genome count ${N_GENOMES}" >&2
        exit 1
    fi
    G="${GENOMES[$SLURM_ARRAY_TASK_ID]}"
else
    echo "ERROR: set GENOME= or use SLURM array" >&2
    exit 1
fi

FNA="${REPO_DIR}/phase0/genomes/fasta/${G}.fna"
GFF="${REPO_DIR}/phase0/genomes/gff3/${G}.gff3"
[ -f "${GFF}" ] || GFF="${REPO_DIR}/phase0/genomes/gff3/${G}.gff"
for f in "${FNA}" "${GFF}"; do
    [ -f "${f}" ] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

ROUTING_SHARD="${REPO_DIR}/phase0/features/routing_shards/${G}"
MODEL_NAME="moe_f1"
mkdir -p "${ROUTING_SHARD}"

echo "Job ${SLURM_JOB_ID:-local} array ${SLURM_ARRAY_TASK_ID:-na}: genome=${G}"
echo "MOE_CHECKPOINT=${MOE_CHECKPOINT}"
echo "NEMO_SIF=${NEMO_SIF}"

[ -f "${NEMO_SIF}" ] || { echo "ERROR: container not found: ${NEMO_SIF}" >&2; exit 1; }
[ -d "${MOE_CHECKPOINT}" ] || { echo "ERROR: checkpoint not found: ${MOE_CHECKPOINT}" >&2; exit 1; }

srun apptainer exec --nv \
    --bind /global/scratch/users \
    --bind "${REPO_DIR}:${REPO_DIR}" \
    "${NEMO_SIF}" \
    python "${REPO_DIR}/eval/eval_routing_fingerprint.py" \
        --checkpoint "${MOE_CHECKPOINT}" \
        --config "${MOE_CONFIG}" \
        --genomes-dir "${REPO_DIR}/phase0/genomes/fasta" \
        --gff-dir "${REPO_DIR}/phase0/genomes/gff3" \
        --output-dir "${ROUTING_SHARD}" \
        --model-name "${MODEL_NAME}" \
        --genome "${G}" \
        --strand-correct

echo "Shard done: ${ROUTING_SHARD}"
