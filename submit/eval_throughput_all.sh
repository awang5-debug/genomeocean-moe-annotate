#!/bin/bash
#SBATCH --job-name=eval_throughput_all
#SBATCH --account=pc_jgiga
#SBATCH --partition=es2
#SBATCH --qos=es2_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=14
#SBATCH --gres=gpu:H200:1
#SBATCH --mem-per-cpu=18400M
#SBATCH --time=2:00:00
# Log output: override via sbatch --output/--error for correct pilot directory
# e.g., PILOT=main sbatch --output=experiments/logs/main/eval/%x_%j.out --error=experiments/logs/main/eval/%x_%j.err submit/eval_throughput_all.sh
#SBATCH --output=experiments/logs/main/eval/%x_%j.out
#SBATCH --error=experiments/logs/main/eval/%x_%j.err

# Re-run all throughput evals with updated eval_throughput.py:
#   - GQA-aware active param estimation
#   - Pre-loaded GPU batches (excludes dataloader overhead)
#   - Interval-based variance (mean ± std)
#   - dtype logging

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"

# Pilot selection: PILOT=main BATCH_SIZE=512 sbatch submit/eval_throughput_all.sh
PILOT=${PILOT:-main}
BATCH_SIZE=${BATCH_SIZE:-4}

# Find latest checkpoint for a given pilot/strategy
source "$REPO_DIR/submit/lib/checkpoints.sh"

echo "Using PILOT=$PILOT"

RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}/throughput/bs${BATCH_SIZE}"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"

echo "========================================="
echo "Throughput Evaluation (all models)"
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

mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" experiments/logs "$RESULTS_DIR"

cd "$REPO_DIR"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

COMMON_ARGS="--data-path $DATA_PATH --batch-size $BATCH_SIZE --num-batches 20 --interval-size 5"

HF_MOE_UPCYCLED="$SCRATCH_DIR/checkpoints/hf_moe_upcycled"
HF_MOE_SCRATCH="$SCRATCH_DIR/checkpoints/hf_moe_scratch"

echo ""
echo "--- [1/4] GO-100M (HF) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type dense \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/go_100m.json"

echo ""
echo "--- [2/4] GO-500M (HF) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type dense \
        --model DOEJGI/GenomeOcean-500M \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/go_500m.json"

echo ""
echo "--- [3/4] MoE-Upcycled (HF) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type dense \
        --model "$HF_MOE_UPCYCLED" \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/moe_upcycled.json"

echo ""
echo "--- [4/4] MoE-Scratch (HF) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type dense \
        --model "$HF_MOE_SCRATCH" \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/moe_scratch.json"

echo ""
echo "========================================="
echo "All throughput evals complete."
echo "Results in: $RESULTS_DIR/"
echo "Job finished: $(date)"
