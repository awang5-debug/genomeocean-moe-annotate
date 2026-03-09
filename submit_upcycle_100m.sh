#!/bin/bash
#SBATCH --job-name=upcycle_100m
#SBATCH --account=pc_jgiga
#SBATCH --partition=es0
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --gres=gpu:1
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=experiments/logs/upcycle_%j.out
#SBATCH --error=experiments/logs/upcycle_%j.err

# Usage:
#   sbatch submit_upcycle_100m.sh mcore
#   sbatch submit_upcycle_100m.sh dropout05 0.5
#   sbatch submit_upcycle_100m.sh noise 0.02
#
# Arguments:
#   $1 - Strategy name: mcore, dropout05, noise, etc.
#   $2 - (Optional) Drop rate for dropout / noise-mag for noise (e.g., 0.5 or 0.02)

STRATEGY=${1:-mcore}
RATE=${2:-}

echo "========================================="
echo "GenomeOcean MoE Upcycling (100M) - Strategy: $STRATEGY"
echo "========================================="
echo "Job started: $(date)"
echo "Node: $(hostname)"

# Paths
REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"

SOURCE_MODEL="DOEJGI/GenomeOcean-100M"
TARGET_DIR="$SCRATCH_DIR/checkpoints/upcycled_100m_${STRATEGY}"
CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"

# Cache to scratch
export HF_HOME="$SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="$SCRATCH_DIR/.cache/torch"

mkdir -p "$HF_HOME"
mkdir -p "$TORCH_HOME"
mkdir -p "$(dirname $TARGET_DIR)"

echo "Source: $SOURCE_MODEL"
echo "Target: $TARGET_DIR"
echo "Config: $CONFIG"
echo "Strategy: $STRATEGY"

cd "$REPO_DIR"

# NeMo container
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

# Build strategy arguments
# Map strategy name to upcycle.py --strategy flag
# (strip trailing digits to get base strategy, e.g. dropout05 -> dropout)
BASE_STRATEGY=$(echo "$STRATEGY" | sed 's/[0-9.]*$//')
STRATEGY_ARGS="--strategy $BASE_STRATEGY"

if [ -n "$RATE" ]; then
    if [ "$BASE_STRATEGY" = "noise" ]; then
        STRATEGY_ARGS="$STRATEGY_ARGS --noise-mag $RATE"
        echo "Noise magnitude: $RATE"
    else
        STRATEGY_ARGS="$STRATEGY_ARGS --drop-rate $RATE"
        echo "Drop rate: $RATE"
    fi
fi

singularity exec --nv \
    --bind "$REPO_DIR:$REPO_DIR" \
    --bind "$SCRATCH_DIR:$SCRATCH_DIR" \
    --env HF_HOME="$HF_HOME" \
    --env TRANSFORMERS_CACHE="$HF_HOME" \
    --env TORCH_HOME="$TORCH_HOME" \
    "$CONTAINER_IMAGE" \
    python upcycle.py \
        --source "$SOURCE_MODEL" \
        --target "$TARGET_DIR" \
        --config "$CONFIG" \
        --source-type hf \
        $STRATEGY_ARGS

echo "Job finished: $(date)"
