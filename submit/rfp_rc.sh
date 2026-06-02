#!/bin/bash
#SBATCH --job-name=rfp_rc_p4up
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=2:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

export HF_HOME="/global/scratch/users/junhohong2028/genomeocean_moe/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TMPDIR="/global/scratch/users/junhohong2028/genomeocean_moe/.tmp"
mkdir -p "$TMPDIR" experiments/logs

echo "========================================="
echo "Routing Fingerprint RC-only Extraction"
echo "========================================="
echo "Job started: $(date)"

cd "$REPO_DIR"

CKPT="/global/scratch/users/junhohong2028/genomeocean_moe/outputs/lr_match_dropout05/stage1/step-step=49999-last"
CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
OUTPUT_DIR="$REPO_DIR/experiments/results/lr_match/routing_fingerprints_rc"

srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_routing_fingerprint.py \
        --checkpoint "$CKPT" --config "$CONFIG" \
        --genomes-dir data/reference_genomes/fasta \
        --gff-dir data/reference_genomes/gff3 \
        --model-name moe_upcycled \
        --output-dir "$OUTPUT_DIR" \
        --rc-only

echo "Job finished: $(date)"
