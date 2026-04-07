#!/bin/bash
#SBATCH --job-name=frag_routing
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --gres=gpu:A40:1
#SBATCH --cpus-per-task=16
#SBATCH --ntasks=1
#SBATCH --mem=64G
#SBATCH --time=01:00:00
# Log output: set via PILOT env var. Default: pilot2/specialization/
# Usage: PILOT=pilot3 sbatch --output=experiments/logs/pilot3/specialization/%x_%j.out --error=experiments/logs/pilot3/specialization/%x_%j.err submit/test_fragment_routing.sh <strategy>
#SBATCH --output=experiments/logs/pilot2/specialization/frag_routing_%j.out
#SBATCH --error=experiments/logs/pilot2/specialization/frag_routing_%j.err

# Per-fragment expert routing analysis on training data.
# Tests whether "balanced" batch-level routing masks per-fragment concentration.
#
# Usage:
#   sbatch submit/test_fragment_routing.sh scratch
#   sbatch submit/test_fragment_routing.sh dropout05

set -euo pipefail

STRATEGY="${1:?Usage: sbatch submit/test_fragment_routing.sh <scratch|dropout05>}"

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"
CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"

# Find latest checkpoint for this strategy
PILOT="pilot2"
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* \
        2>/dev/null | grep -v 'last' | sort -t= -k3 -n | tail -1
}

CHECKPOINT="$(latest_ckpt "$STRATEGY")"
if [ -z "$CHECKPOINT" ]; then
    echo "ERROR: No checkpoint found for ${PILOT}_${STRATEGY}"
    exit 1
fi

OUTPUT_DIR="$REPO_DIR/experiments/results/$PILOT/fragment_routing"
mkdir -p "$OUTPUT_DIR"
mkdir -p "$REPO_DIR/experiments/logs"

echo "Job ID: $SLURM_JOB_ID"
echo "Node: $(hostname)"
echo "GPU: $(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null || echo 'N/A')"
echo "Strategy: $STRATEGY"
echo "Checkpoint: $CHECKPOINT"
echo "Start: $(date)"

srun apptainer exec --nv \
    --bind /global/scratch/users/junhohong2028 \
    "$CONTAINER_IMAGE" \
    python "$REPO_DIR/eval/test_fragment_routing.py" \
        --checkpoint "$CHECKPOINT" \
        --config "$CONFIG" \
        --data-path "$DATA_PATH" \
        --num-batches 50 \
        --batch-size 4 \
        --model-label "$STRATEGY" \
        --output-dir "$OUTPUT_DIR"

echo "Done: $(date)"
