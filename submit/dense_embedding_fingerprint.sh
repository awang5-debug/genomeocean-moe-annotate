#!/bin/bash
#SBATCH --job-name=dense_efp
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Per-gene mean-pooled final-hidden embeddings from dense GenomeOcean-100M
# (or any HF dense FM) on the same 20 reference genomes used for MoE routing
# fingerprints. Strand-corrected. Used as the dense baseline for the MoE
# routing-vs-clustering RQ2 analysis.
#
# Usage:
#   sbatch submit/dense_embedding_fingerprint.sh [HF_MODEL_ID] [OUTPUT_NAME]

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

MODEL_ID="${1:-DOEJGI/GenomeOcean-100M}"
NAME="${2:-go100m_dense}"

export HF_HOME="/global/scratch/users/junhohong2028/genomeocean_moe/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TMPDIR="/global/scratch/users/junhohong2028/genomeocean_moe/.tmp"
mkdir -p "$TMPDIR" experiments/logs

OUTPUT_DIR="$REPO_DIR/experiments/results/lr_match/dense_fingerprints_${NAME}"

cd "$REPO_DIR"
echo "Job started: $(date)"
echo "  model:      $MODEL_ID"
echo "  output:     $OUTPUT_DIR"

srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_dense_embedding_fingerprint.py \
        --model "$MODEL_ID" \
        --genomes-dir data/reference_genomes/fasta \
        --gff-dir data/reference_genomes/gff3 \
        --model-name "$NAME" \
        --output-dir "$OUTPUT_DIR" \
        --strand-correct

echo "Job finished: $(date)"
