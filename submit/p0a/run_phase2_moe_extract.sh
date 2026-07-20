#!/bin/bash
#SBATCH --job-name=p0a_phase2_moe_g
#SBATCH --account=pc_jgiga
#SBATCH --partition=es0
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --gres=gpu:GRTX2080TI:1
#SBATCH --mem=64G
#SBATCH --time=6:00:00
#SBATCH --output=phase0/logs/p0a_phase2_moe_g_%A_%a.out
#SBATCH --error=phase0/logs/p0a_phase2_moe_g_%A_%a.err
#SBATCH --array=0-149

# Phase 2 MoE routing extract (one panel genome per array task).
# Genomes are stored as *.fna.gz / *.gff.gz; this job stages uncompressed
# copies for eval_routing_fingerprint.py (expects *.fna + *.gff).
#
#   sbatch submit/p0a/run_phase2_moe_extract.sh
#   # smoke (MUST override array to match):
#   PHASE2_MOE_SMOKE=1 sbatch --array=0-1 submit/p0a/run_phase2_moe_extract.sh
#
# After array completes:
#   sbatch submit/p0a/run_phase2_moe_merge.sh
#
# LRC prereqs: NEMO_SIF + MOE_CHECKPOINT (see submit/lib/moe_env.sh), es0 GPU.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"
mkdir -p phase0/logs

source "${REPO_DIR}/phase0/p0a/env.sh"
# shellcheck source=/dev/null
source "${REPO_DIR}/submit/lib/moe_env.sh"

FASTA_DIR="${PHASE2_FASTA_DIR:-${REPO_DIR}/phase0/genomes/phase2/fasta}"
GFF_DIR="${PHASE2_GFF_DIR:-${REPO_DIR}/phase0/genomes/phase2/gff3}"
SHARD_ROOT="${PHASE2_MOE_SHARDS:-${REPO_DIR}/phase0/features_phase2/routing_shards}"
STAGE_ROOT="${PHASE2_MOE_STAGE:-${PHASE0_SCRATCH}/phase2_moe_stage}"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"

mapfile -t GENOMES < <(
  if [[ -f "${PANEL}" ]]; then
    awk -F'\t' 'NR==1{for(i=1;i<=NF;i++) if($i=="genome_id") c=i; next} {print $c}' "${PANEL}" | sort
  else
    find "${FASTA_DIR}" -name '*.fna.gz' -printf '%f\n' | sed 's/\.fna\.gz$//' | sort
  fi
)
N_GENOMES="${#GENOMES[@]}"
if [[ "${N_GENOMES}" -eq 0 ]]; then
  echo "ERROR: no genomes (panel empty / no *.fna.gz under ${FASTA_DIR})" >&2
  exit 1
fi

if [[ "${PHASE2_MOE_SMOKE:-0}" == "1" ]]; then
  GENOMES=("${GENOMES[@]:0:2}")
  N_GENOMES=2
  echo "SMOKE: restricting to ${N_GENOMES} genomes"
fi

if [[ -z "${SLURM_ARRAY_TASK_ID:-}" ]]; then
  echo "ERROR: submit as Slurm array (expected --array=0-$((N_GENOMES - 1)))" >&2
  exit 1
fi
if [[ "${SLURM_ARRAY_TASK_ID}" -ge "${N_GENOMES}" ]]; then
  echo "ERROR: array task ${SLURM_ARRAY_TASK_ID} >= genome count ${N_GENOMES}" >&2
  exit 1
fi

G="${GENOMES[$SLURM_ARRAY_TASK_ID]}"
FA_GZ="${FASTA_DIR}/${G}.fna.gz"
GFF_GZ="${GFF_DIR}/${G}.gff.gz"
[[ -f "${GFF_GZ}" ]] || GFF_GZ="${GFF_DIR}/${G}.gff3.gz"
for f in "${FA_GZ}" "${GFF_GZ}"; do
  [[ -f "${f}" ]] || { echo "ERROR: missing ${f}" >&2; exit 1; }
done

STAGE="${STAGE_ROOT}/${G}"
FA_DIR="${STAGE}/fasta"
GFF_ST="${STAGE}/gff"
rm -rf "${STAGE}"
mkdir -p "${FA_DIR}" "${GFF_ST}" "${SHARD_ROOT}"
gunzip -c "${FA_GZ}" > "${FA_DIR}/${G}.fna"
gunzip -c "${GFF_GZ}" > "${GFF_ST}/${G}.gff"

ROUTING_SHARD="${SHARD_ROOT}/${G}"
MODEL_NAME="moe_f1"
mkdir -p "${ROUTING_SHARD}"

echo "Job ${SLURM_JOB_ID:-local} array ${SLURM_ARRAY_TASK_ID}: genome=${G}"
echo "FASTA_DIR=${FASTA_DIR} staged=${FA_DIR}"
echo "MOE_CHECKPOINT=${MOE_CHECKPOINT}"
echo "NEMO_SIF=${NEMO_SIF}"

[[ -f "${NEMO_SIF}" ]] || { echo "ERROR: container not found: ${NEMO_SIF}" >&2; exit 1; }
[[ -d "${MOE_CHECKPOINT}" ]] || { echo "ERROR: checkpoint not found: ${MOE_CHECKPOINT}" >&2; exit 1; }

srun apptainer exec --nv \
  --bind /global/scratch/users \
  --bind "${REPO_DIR}:${REPO_DIR}" \
  --bind "${STAGE}:${STAGE}" \
  "${NEMO_SIF}" \
  python "${REPO_DIR}/eval/eval_routing_fingerprint.py" \
    --checkpoint "${MOE_CHECKPOINT}" \
    --config "${MOE_CONFIG}" \
    --genomes-dir "${FA_DIR}" \
    --gff-dir "${GFF_ST}" \
    --output-dir "${ROUTING_SHARD}" \
    --model-name "${MODEL_NAME}" \
    --genome "${G}" \
    --strand-correct

# free staged fasta/gff
rm -rf "${STAGE}"

echo "Shard done: ${ROUTING_SHARD}"
ls -lh "${ROUTING_SHARD}" | head
