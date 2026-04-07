#!/bin/bash
#SBATCH --job-name=eval_throughput_all
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=1:00:00
# Log output: override via sbatch --output/--error for correct pilot directory
# e.g., PILOT=pilot3 sbatch --output=experiments/logs/pilot3/eval/%x_%j.out --error=experiments/logs/pilot3/eval/%x_%j.err submit/eval_throughput_all.sh
#SBATCH --output=experiments/logs/pilot2/eval/%x_%j.out
#SBATCH --error=experiments/logs/pilot2/eval/%x_%j.err

# Re-run all throughput evals with updated eval_throughput.py:
#   - GQA-aware active param estimation
#   - Pre-loaded GPU batches (excludes dataloader overhead)
#   - Interval-based variance (mean ± std)
#   - dtype logging

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"

# Pilot selection: PILOT=pilot2 sbatch submit/eval_throughput_all.sh
PILOT=${PILOT:-pilot1}

# Find latest checkpoint for a given pilot/strategy
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1
}

echo "Using PILOT=$PILOT"

RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}/throughput"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"
CONFIG_DENSE_ACTIVE="$REPO_DIR/configs/config_100m_dense_active.yaml"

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

COMMON_ARGS="--data-path $DATA_PATH --batch-size 4 --num-batches 50 --interval-size 10"

echo ""
echo "--- [1/4] Dense 100M (HF) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type dense \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/dense_100m.json"

echo ""
echo "--- [2/4] Dense-200M (active-param matched) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type moe \
        --checkpoint "$(latest_ckpt dense_active)" \
        --config "$CONFIG_DENSE_ACTIVE" \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/dense_200m.json"

echo ""
echo "--- [3/4] MoE-Upcycled (dropout05) ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type moe \
        --checkpoint "$(latest_ckpt dropout05)" \
        --config "$CONFIG_MOE" \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/moe_upcycled.json"

echo ""
echo "--- [4/4] MoE-Scratch ---"
srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    "$CONTAINER_IMAGE" \
    python eval/eval_throughput.py \
        --model-type moe \
        --checkpoint "$(latest_ckpt scratch)" \
        --config "$CONFIG_MOE" \
        $COMMON_ARGS \
        --output-json "$RESULTS_DIR/moe_scratch.json"

echo ""
echo "========================================="
echo "All throughput evals complete."
echo "Results in: $RESULTS_DIR/"
echo "Job finished: $(date)"
