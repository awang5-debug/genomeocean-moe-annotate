#!/bin/bash
#SBATCH --job-name=convert_hf_throughput
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=2:00:00
#SBATCH --output=experiments/logs/convert_throughput_%j.out
#SBATCH --error=experiments/logs/convert_throughput_%j.err

# Converts pilot3 MoE checkpoints to HuggingFace format, then runs
# throughput evaluation on the HF models for fair comparison with
# published GenomeOcean baselines.

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"
CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
CONTAINER="$REPO_DIR/nemo_25.09.sif"

# Checkpoint paths
CKPT_UPCYCLED="$SCRATCH_DIR/outputs/pilot3_dropout05/stage1/step-step=49999"
CKPT_SCRATCH="$SCRATCH_DIR/outputs/pilot3_scratch/stage1/step-step=49999"

# HF output paths
HF_UPCYCLED="$SCRATCH_DIR/checkpoints/hf_moe_upcycled"
HF_SCRATCH="$SCRATCH_DIR/checkpoints/hf_moe_scratch"

RESULTS_DIR="$REPO_DIR/experiments/results/pilot3/throughput_hf"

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

mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$RESULTS_DIR" experiments/logs

cd "$REPO_DIR"

RUN="srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    --bind /global/scratch/users/zhongwang \
    $CONTAINER"

echo "========================================="
echo "Step 1: Convert MoE-Upcycled to HF"
echo "========================================="
echo "$(date)"

if [ -f "$HF_UPCYCLED/model.safetensors" ]; then
    echo "HF MoE-Upcycled already exists, skipping conversion."
else
    $RUN python scripts/convert_mcore_to_hf.py \
        --checkpoint "$CKPT_UPCYCLED" \
        --config "$CONFIG" \
        --output "$HF_UPCYCLED" \
        --model-name "GenomeOcean-MoE-Upcycled"
fi

echo "========================================="
echo "Step 2: Convert MoE-Scratch to HF"
echo "========================================="
echo "$(date)"

if [ -f "$HF_SCRATCH/model.safetensors" ]; then
    echo "HF MoE-Scratch already exists, skipping conversion."
else
    $RUN python scripts/convert_mcore_to_hf.py \
        --checkpoint "$CKPT_SCRATCH" \
        --config "$CONFIG" \
        --output "$HF_SCRATCH" \
        --model-name "GenomeOcean-MoE-Scratch"
fi

echo "========================================="
echo "Step 3: Throughput — MoE-Upcycled (HF)"
echo "========================================="
echo "$(date)"

$RUN python eval/eval_throughput.py \
    --model-type dense \
    --model "$HF_UPCYCLED" \
    --data-path "$DATA_PATH" \
    --batch-size 4 --num-batches 50 \
    --output-json "$RESULTS_DIR/moe_upcycled_hf.json"

echo "========================================="
echo "Step 4: Throughput — MoE-Scratch (HF)"
echo "========================================="
echo "$(date)"

$RUN python eval/eval_throughput.py \
    --model-type dense \
    --model "$HF_SCRATCH" \
    --data-path "$DATA_PATH" \
    --batch-size 4 --num-batches 50 \
    --output-json "$RESULTS_DIR/moe_scratch_hf.json"

echo "========================================="
echo "Done!"
echo "========================================="
echo "$(date)"
echo "Results in: $RESULTS_DIR"
