#!/bin/bash
#SBATCH --job-name=eval_val
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=1:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit_eval.sh dense
#   sbatch submit_eval.sh moe
#   sbatch submit_eval.sh experts [checkpoint_path]   # Analyze MoE expert usage
#   sbatch submit_eval.sh throughput [dense|moe]      # Throughput (tokens/sec) + efficiency
#
# Args:
#   $1 - Model type: dense, moe, experts, or throughput
#   $2 - (experts/moe) Optional checkpoint path; (throughput) dense or moe

MODEL_TYPE=${1:-dense}
REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"

echo "========================================="
echo "Val Loss Evaluation - $MODEL_TYPE"
echo "========================================="
echo "Job started: $(date)"

export HF_HOME="$SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="$SCRATCH_DIR/.cache/torch"
export TMPDIR="$SCRATCH_DIR/.tmp"
export APPTAINER_TMPDIR="$TMPDIR"
export APPTAINER_CACHEDIR="$SCRATCH_DIR/.apptainer_cache"
export APPTAINERENV_HF_HOME="$HF_HOME"
export APPTAINERENV_TRANSFORMERS_CACHE="$HF_HOME"
export APPTAINERENV_TORCH_HOME="$TORCH_HOME"
export APPTAINERENV_TMPDIR="$TMPDIR"

mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" experiments/logs

cd "$REPO_DIR"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

if [ "$MODEL_TYPE" = "throughput" ]; then
    THRU_TYPE="${2:-dense}"
    if [ "$THRU_TYPE" = "moe" ]; then
        CKPT="${3:-$SCRATCH_DIR/outputs/pilot1_dropout05/stage1/step-step=9999-last}"
        CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval_throughput.py \
                --model-type moe --checkpoint "$CKPT" --config "$CONFIG" \
                --data-path "$DATA_PATH" --batch-size 4 --num-batches 50
    else
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval_throughput.py \
                --model-type dense --data-path "$DATA_PATH" \
                --batch-size 4 --num-batches 50
    fi
elif [ "$MODEL_TYPE" = "experts" ]; then
    CKPT="${2:-$SCRATCH_DIR/outputs/pilot1_mcore/stage1/step-step=9999-last}"
    CONFIG="${3:-$REPO_DIR/configs/config_100m_moe.yaml}"
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval_moe_experts.py \
            --data-path "$DATA_PATH" --checkpoint "$CKPT" --config "$CONFIG" \
            --batch-size 4 --num-batches 20
elif [ "$MODEL_TYPE" = "moe" ]; then
    CKPT="${2:-$SCRATCH_DIR/outputs/pilot1_mcore/stage1/step-step=9999-last/weights}"
    CONFIG="${3:-$REPO_DIR/configs/config_100m_moe.yaml}"
    if [ ! -d "$CKPT" ]; then
        echo "ERROR: MoE checkpoint not found: $CKPT"
        exit 1
    fi
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval_val_loss.py \
            --data-path "$DATA_PATH" \
            --model-type moe \
            --checkpoint "$CKPT" \
            --config "$CONFIG" \
            --batch-size 4 \
            --limit-batches 20
else
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval_val_loss.py \
            --data-path "$DATA_PATH" \
            --model-type dense \
            --batch-size 4 \
            --limit-batches 20
fi

echo "Job finished: $(date)"
