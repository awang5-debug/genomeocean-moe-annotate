#!/bin/bash
#SBATCH --job-name=gfmarena
#SBATCH --account=pc_jgiga
#SBATCH --partition=es1
#SBATCH --qos=es_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --gres=gpu:A40:1
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit/gfmarena.sh embed-align <model_a_label> <model_b_label> <dataset>
#   sbatch submit/gfmarena.sh battle-bot <proposer_label> <solver_label>
#
# Model labels:
#   dense_active  — Dense 200M (NeMo checkpoint, genomeocean_moe type)
#   dropout05     — MoE upcycled dropout (NeMo checkpoint)
#   scratch       — MoE from scratch (NeMo checkpoint)
#   genomeocean   — GenomeOcean-100M (HuggingFace, genomeocean type)
#
# Examples:
#   sbatch submit/gfmarena.sh embed-align dense_active dropout05 /path/to/sequences.json
#   sbatch submit/gfmarena.sh embed-align genomeocean dropout05 /path/to/sequences.json
#   sbatch submit/gfmarena.sh battle-bot dropout05 scratch

TASK=${1:-embed-align}
MODEL_A_LABEL=${2:-dense_active}
MODEL_B_LABEL=${3:-dropout05}
DATASET=${4:-}

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
GFMARENA_DIR="/global/scratch/users/junhohong2028/gFMaReNa"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
MOE_CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"
DENSE_CONFIG="$REPO_DIR/configs/config_100m_dense_active.yaml"

# Pilot selection: PILOT=pilot2 sbatch submit/gfmarena.sh ...
PILOT=${PILOT:-pilot1}

# Find latest non-"last" checkpoint for a given pilot/strategy
latest_ckpt() {
    local strategy="$1"
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${strategy}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1
}

echo "========================================="
echo "gFMaReNa Evaluation - $TASK"
echo "Model A: $MODEL_A_LABEL"
echo "Model B: $MODEL_B_LABEL"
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

# -------------------------------------------------------------------
# Resolve model label to CLI arguments
# -------------------------------------------------------------------
resolve_model_args() {
    local prefix=$1
    local label=$2

    case "$label" in
        dense_active)
            local ckpt=$(latest_ckpt dense_active)
            echo "--${prefix} dense_200m \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $DENSE_CONFIG"
            ;;
        dropout05)
            local ckpt=$(latest_ckpt dropout05)
            echo "--${prefix} moe_upcycled_dropout \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $MOE_CONFIG"
            ;;
        scratch)
            local ckpt=$(latest_ckpt scratch)
            echo "--${prefix} moe_scratch \
                  --${prefix}-type genomeocean_moe \
                  --${prefix}-checkpoint $ckpt \
                  --${prefix}-config $MOE_CONFIG"
            ;;
        genomeocean)
            echo "--${prefix} DOEJGI/GenomeOcean-100M \
                  --${prefix}-type genomeocean"
            ;;
        genomeocean500m)
            echo "--${prefix} DOEJGI/GenomeOcean-500M \
                  --${prefix}-type genomeocean"
            ;;
        genomeocean4b)
            echo "--${prefix} DOEJGI/GenomeOcean-4B \
                  --${prefix}-type genomeocean"
            ;;
        *)
            echo "ERROR: Unknown model label: $label" >&2
            exit 1
            ;;
    esac
}

echo "Using PILOT=$PILOT"

if [ "$TASK" = "embed-align" ]; then
    if [ -z "$DATASET" ]; then
        echo "ERROR: embed-align requires a dataset path as 4th argument"
        exit 1
    fi

    MODEL_A_ARGS=$(resolve_model_args "model-a" "$MODEL_A_LABEL")
    MODEL_B_ARGS=$(resolve_model_args "model-b" "$MODEL_B_LABEL")
    DATASET_NAME=$(basename "$DATASET" .txt)
    OUTPUT_DIR="experiments/gfmarena/${PILOT}/embed_align/${MODEL_A_LABEL}_vs_${MODEL_B_LABEL}/${DATASET_NAME}"
    mkdir -p "$OUTPUT_DIR"

    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        bash -c "cd $GFMARENA_DIR && pip install -e . --quiet --no-build-isolation 2>/dev/null || pip install -e . --quiet && \
                 python -m gfmarena.cli embed-align \
                     $MODEL_A_ARGS \
                     $MODEL_B_ARGS \
                     --dataset $DATASET \
                     --batch-size 4 \
                     --sample-size 5000 \
                     --output-json $REPO_DIR/$OUTPUT_DIR/metrics.json \
                     --output-matrix $REPO_DIR/$OUTPUT_DIR/matrix.npy"

elif [ "$TASK" = "battle-bot" ]; then
    PROPOSER_ARGS=$(resolve_model_args "proposer" "$MODEL_A_LABEL")
    SOLVER_ARGS=$(resolve_model_args "solver" "$MODEL_B_LABEL")
    OUTPUT_DIR="experiments/gfmarena/${PILOT}/battle_bot/${MODEL_A_LABEL}_vs_${MODEL_B_LABEL}"
    mkdir -p "$OUTPUT_DIR"

    PROMPT_FILE_ARG=""
    if [ -n "$DATASET" ]; then
        PROMPT_FILE_ARG="--prompt-file $DATASET"
    fi

    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        bash -c "cd $GFMARENA_DIR && pip install -e . --quiet --no-build-isolation 2>/dev/null || pip install -e . --quiet && \
                 python -m gfmarena.cli battle-bot \
                     $PROPOSER_ARGS \
                     $SOLVER_ARGS \
                     --output-dir $REPO_DIR/$OUTPUT_DIR \
                     $PROMPT_FILE_ARG"
else
    echo "ERROR: Unknown task: $TASK (expected embed-align or battle-bot)"
    exit 1
fi

echo "Job finished: $(date)"
