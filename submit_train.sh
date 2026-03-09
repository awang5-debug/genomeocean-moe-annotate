#!/bin/bash
#SBATCH --job-name=train_moe
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=2
#SBATCH --cpus-per-task=14
#SBATCH --gres=gpu:A40:2
#SBATCH --time=72:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit_train.sh noise               # train from noise-upcycled ckpt (lr=5e-5)
#   sbatch submit_train.sh dropout05           # train from dropout-upcycled ckpt
#   sbatch submit_train.sh scratch             # MoE from scratch (lr from config)
#   sbatch submit_train.sh dense_active        # Dense baseline (active-param matched), from scratch
#   sbatch submit_train.sh noise resume        # resume a noise training run
#
# Chinchilla (single schedule for full runs): 20 tokens/param, 218K steps.
RESEARCH_MAX_STEPS=218000
RESEARCH_WARMUP_STEPS=10000

STRATEGY=${1:-noise}
PHASE=${2:-}              # "" | resume

if [ "$STRATEGY" = "mcore" ]; then
    echo "ERROR: mcore is deprecated for research. Use dropout05, noise, scratch, or dense_active."
    exit 1
fi
if [ "$STRATEGY" != "scratch" ] && [ "$STRATEGY" != "dropout05" ] && [ "$STRATEGY" != "noise" ] && [ "$STRATEGY" != "dense_active" ]; then
    echo "ERROR: STRATEGY must be scratch, dropout05, noise, or dense_active (got: $STRATEGY)"
    exit 1
fi
if [ -n "$PHASE" ] && [ "$PHASE" != "resume" ]; then
    echo "ERROR: PHASE (2nd arg) must be 'resume' or empty (got: $PHASE)"
    exit 1
fi

echo "========================================="
echo "GenomeOcean MoE Training - Strategy: $STRATEGY, Phase: ${PHASE:-default}"
echo "========================================="
echo "Job started: $(date)"
echo "Node: $(hostname)"

# Paths
REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"

# Dense-active baseline uses its own config (active params = MoE top-2)
if [ "$STRATEGY" = "dense_active" ]; then
    CONFIG="$REPO_DIR/configs/config_100m_dense_active.yaml"
else
    CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
fi
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"
SAVE_DIR="$SCRATCH_DIR/outputs"

INIT_CKPT="$SCRATCH_DIR/checkpoints/upcycled_100m_${STRATEGY}/iter_0000001"
if [ "$STRATEGY" != "scratch" ] && [ "$STRATEGY" != "dense_active" ] && [ "$PHASE" != "resume" ]; then
    if [ ! -d "$INIT_CKPT" ]; then
        echo "ERROR: Checkpoint not found: $INIT_CKPT"
        ls -ld "$SCRATCH_DIR/checkpoints/upcycled_100m_"* 2>/dev/null || true
        exit 1
    fi
fi

# Cache to scratch
export HF_HOME="$SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="$SCRATCH_DIR/.cache/torch"

# WandB configuration
export WANDB_API_KEY="${WANDB_API_KEY}"
export WANDB_DIR="$SCRATCH_DIR/.wandb"
mkdir -p "$WANDB_DIR"

# Apptainer tmp dirs (apptainer is the modern replacement for singularity)
export TMPDIR="$SCRATCH_DIR/.tmp"
export APPTAINER_TMPDIR="$TMPDIR"
export APPTAINER_CACHEDIR="$SCRATCH_DIR/.apptainer_cache"

# Pass environment variables into the container via APPTAINERENV_ prefix
export APPTAINERENV_HF_HOME="$HF_HOME"
export APPTAINERENV_TRANSFORMERS_CACHE="$HF_HOME"
export APPTAINERENV_TORCH_HOME="$TORCH_HOME"
export APPTAINERENV_TMPDIR="$TMPDIR"
export APPTAINERENV_WANDB_API_KEY="${WANDB_API_KEY}"
export APPTAINERENV_WANDB_DIR="$WANDB_DIR"

mkdir -p "$HF_HOME"
mkdir -p "$TORCH_HOME"
mkdir -p "$TMPDIR"
mkdir -p "$APPTAINER_CACHEDIR"
mkdir -p "$(dirname $SAVE_DIR)"
mkdir -p experiments/logs

PILOT="pilot1_${STRATEGY}"

if [ "$PHASE" = "resume" ]; then
    CKPT_ARG="--resume"
    echo "Mode: RESUME from last training checkpoint (pilot=$PILOT)"
elif [ "$STRATEGY" = "scratch" ] || [ "$STRATEGY" = "dense_active" ]; then
    CKPT_ARG=""
    echo "Mode: TRAIN FROM SCRATCH (no init checkpoint)"
    [ "$STRATEGY" = "dense_active" ] && echo "  Dense baseline (active-param matched to MoE)"
else
    CKPT_ARG="--init-from $INIT_CKPT"
    echo "Mode: INIT from upcycled checkpoint $INIT_CKPT"
fi

MAX_STEPS=$RESEARCH_MAX_STEPS

echo "Config: $CONFIG"
echo "Init checkpoint: $INIT_CKPT"
echo "Data path: $DATA_PATH"
echo "Save dir: $SAVE_DIR (pilot=$PILOT)"

cd "$REPO_DIR"

# NeMo container
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

# Unique port per job to avoid conflicts when multiple jobs share a node
export MASTER_PORT=$((29500 + SLURM_JOB_ID % 1000))
export APPTAINERENV_MASTER_PORT="$MASTER_PORT"
echo "MASTER_PORT: $MASTER_PORT"

# Lower LR for upcycled models to prevent catastrophic forgetting
LR_ARG=""
if [ "$STRATEGY" != "scratch" ] && [ "$STRATEGY" != "dense_active" ]; then
    LR_ARG="--lr 5e-5"
    echo "Learning rate override: 5e-5 (upcycled model)"
fi

# Training arguments
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python train.py \
        --config-path "$CONFIG" \
        --pilot "$PILOT" \
        --stage stage1 \
        --data-path "$DATA_PATH" \
        $CKPT_ARG \
        $LR_ARG \
        --save-dir "$SAVE_DIR" \
        --num-nodes 1 \
        --devices 2 \
        --max-steps $MAX_STEPS \
        --save-interval 2000 \
        --warmup-steps $RESEARCH_WARMUP_STEPS \
        --global-batch-size 64 \
        --micro-batch-size 32 \
        --tensor-parallel 1 \
        --pipeline-parallel 1 \
        --expert-parallel 1 \
        --limit-val-batches 10 \
        --early-stopping-patience 0 \
        --wandb-project genomeocean-moe \
        --wandb-entity junho5400-northwestern-university

echo "Job finished: $(date)"