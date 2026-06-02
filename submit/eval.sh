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
#   sbatch submit/eval.sh dense
#   sbatch submit/eval.sh moe
#   sbatch submit/eval.sh experts [checkpoint_path]   # Analyze MoE expert usage
#   sbatch submit/eval.sh throughput [dense|moe]      # Throughput (tokens/sec) + efficiency
#   sbatch submit/eval.sh downstream dense <model_path> <model_name>
#   sbatch submit/eval.sh downstream moe <checkpoint_path> <model_name> [config]
#   sbatch submit/eval.sh downstream-prok dense <model_path> <model_name>
#   sbatch submit/eval.sh downstream-prok moe <checkpoint_path> <model_name> [config]
#   sbatch submit/eval.sh downstream-routing moe <checkpoint_path> <model_name> [config]
#       Runs all 3 routing probe modes (routing_concat, routing_only, per_expert)
#   sbatch submit/eval.sh downstream-prok-routing moe <checkpoint_path> <model_name> [config]
#       Same for prokaryotic tasks
#   sbatch submit/eval.sh propose-fold dense <model_path> <model_name>
#   sbatch submit/eval.sh propose-fold moe <checkpoint_path> <model_name> [config]
#   sbatch submit/eval.sh routing-fp <checkpoint_path> <model_name> [config]
#   sbatch submit/eval.sh ablation <checkpoint_path> <model_label> [config] [conditions_json]
#
# Args:
#   $1 - Model type: dense, moe, experts, throughput, downstream, downstream-prok, routing-fp, propose-fold, or ablation
#   $2 - (experts/moe/ablation) Checkpoint path; (throughput) dense or moe
#        (downstream) dense or moe

MODEL_TYPE=${1:-dense}
REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"
PILOT="${PILOT:-main}"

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

mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR" experiments/logs experiments/logs/${PILOT}/eval

cd "$REPO_DIR"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

RESULTS_DIR="$REPO_DIR/experiments/results"

if [ "$MODEL_TYPE" = "propose-fold" ]; then
    PF_TYPE="${2:?Usage: sbatch submit/eval.sh propose-fold <dense|moe> <model_path> <model_name> [config]}"
    MODEL_PATH="${3:?Usage: sbatch submit/eval.sh propose-fold <dense|moe> <model_path> <model_name> [config]}"
    MODEL_NAME="${4:?Usage: sbatch submit/eval.sh propose-fold <dense|moe> <model_path> <model_name> [config]}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/propose_fold"
    NATURAL_FASTA="$REPO_DIR/data/reference_genomes/fasta/ecoli_k12.fna"
    if [ "$PF_TYPE" = "moe" ]; then
        CONFIG="${5:-$REPO_DIR/configs/config_100m_moe.yaml}"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_propose_fold.py \
                --checkpoint "$MODEL_PATH" --config "$CONFIG" \
                --num-seqs 1000 --max-tokens 256 --temperature 0.7 --top-k 4 \
                --model-name "$MODEL_NAME" --output-dir "$OUTPUT_DIR" \
                ${NATURAL_FASTA:+--natural-fasta "$NATURAL_FASTA"}
    else
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_propose_fold.py \
                --model "$MODEL_PATH" \
                --num-seqs 1000 --max-tokens 256 --temperature 0.7 --top-k 4 \
                --model-name "$MODEL_NAME" --output-dir "$OUTPUT_DIR" \
                ${NATURAL_FASTA:+--natural-fasta "$NATURAL_FASTA"}
    fi
elif [ "$MODEL_TYPE" = "downstream" ]; then
    DS_TYPE="${2:?Usage: sbatch submit/eval.sh downstream <dense|moe> <model_path> <model_name> [config]}"
    MODEL_PATH="${3:?Usage: sbatch submit/eval.sh downstream <dense|moe> <model_path> <model_name> [config]}"
    MODEL_NAME="${4:?Usage: sbatch submit/eval.sh downstream <dense|moe> <model_path> <model_name> [config]}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/downstream"
    if [ "$DS_TYPE" = "moe" ]; then
        CONFIG="${5:-$REPO_DIR/configs/config_100m_moe.yaml}"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream.py \
                --checkpoint "$MODEL_PATH" --config "$CONFIG" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --output-dir "$OUTPUT_DIR"
    else
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream.py \
                --model "$MODEL_PATH" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --output-dir "$OUTPUT_DIR"
    fi
elif [ "$MODEL_TYPE" = "downstream-prok" ]; then
    DS_TYPE="${2:?Usage: sbatch submit/eval.sh downstream-prok <dense|moe> <model_path> <model_name> [config]}"
    MODEL_PATH="${3:?Usage: sbatch submit/eval.sh downstream-prok <dense|moe> <model_path> <model_name> [config]}"
    MODEL_NAME="${4:?Usage: sbatch submit/eval.sh downstream-prok <dense|moe> <model_path> <model_name> [config]}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/downstream_prok"
    if [ "$DS_TYPE" = "moe" ]; then
        CONFIG="${5:-$REPO_DIR/configs/config_100m_moe.yaml}"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream_prok.py \
                --checkpoint "$MODEL_PATH" --config "$CONFIG" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --output-dir "$OUTPUT_DIR"
    else
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream_prok.py \
                --model "$MODEL_PATH" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --output-dir "$OUTPUT_DIR"
    fi
elif [ "$MODEL_TYPE" = "downstream-routing" ]; then
    # Run all 3 routing-aware probe modes on GUE tasks (MoE only)
    MODEL_PATH="${2:?Usage: sbatch submit/eval.sh downstream-routing moe <checkpoint_path> <model_name> [config]}"
    MODEL_NAME="${3:?Usage: sbatch submit/eval.sh downstream-routing moe <checkpoint_path> <model_name> [config]}"
    CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/downstream"
    for PROBE_MODE in routing_concat routing_only per_expert; do
        echo "--- Running probe_mode=$PROBE_MODE ---"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream.py \
                --checkpoint "$MODEL_PATH" --config "$CONFIG" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --probe-mode "$PROBE_MODE" \
                --output-dir "$OUTPUT_DIR"
    done
elif [ "$MODEL_TYPE" = "downstream-prok-routing" ]; then
    # Run all 3 routing-aware probe modes on prokaryotic tasks (MoE only)
    MODEL_PATH="${2:?Usage: sbatch submit/eval.sh downstream-prok-routing moe <checkpoint_path> <model_name> [config]}"
    MODEL_NAME="${3:?Usage: sbatch submit/eval.sh downstream-prok-routing moe <checkpoint_path> <model_name> [config]}"
    CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/downstream_prok"
    for PROBE_MODE in routing_concat routing_only per_expert; do
        echo "--- Running probe_mode=$PROBE_MODE ---"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_downstream_prok.py \
                --checkpoint "$MODEL_PATH" --config "$CONFIG" \
                --batch-size 32 --model-name "$MODEL_NAME" \
                --probe-mode "$PROBE_MODE" \
                --output-dir "$OUTPUT_DIR"
    done
elif [ "$MODEL_TYPE" = "routing-fp" ]; then
    CKPT="${2:?Usage: sbatch submit/eval.sh routing-fp <checkpoint_path> <model_name> [config]}"
    MODEL_NAME="${3:?Usage: sbatch submit/eval.sh routing-fp <checkpoint_path> <model_name> [config]}"
    CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
    OUTPUT_DIR="$RESULTS_DIR/$PILOT/routing_fingerprints"
    GENOMES_DIR="$REPO_DIR/data/reference_genomes/fasta"
    GFF_DIR="$REPO_DIR/data/reference_genomes/gff3"
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval/eval_routing_fingerprint.py \
            --checkpoint "$CKPT" --config "$CONFIG" \
            --genomes-dir "$GENOMES_DIR" --gff-dir "$GFF_DIR" \
            --model-name "$MODEL_NAME" --output-dir "$OUTPUT_DIR"
elif [ "$MODEL_TYPE" = "ablation" ]; then
    CKPT="${2:?Usage: sbatch submit/eval.sh ablation <checkpoint_path> <model_label> [config] [conditions_json]}"
    MODEL_LABEL="${3:?Usage: sbatch submit/eval.sh ablation <checkpoint_path> <model_label> [config] [conditions_json]}"
    CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
    CONDITIONS_JSON="${5:-$REPO_DIR/eval/ablation_conditions.json}"
    OUTPUT_JSON="$RESULTS_DIR/$PILOT/ablation/${MODEL_LABEL}.json"
    mkdir -p "$(dirname "$OUTPUT_JSON")"
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval/eval_expert_ablation.py \
            --checkpoint "$CKPT" \
            --config "$CONFIG" \
            --model-label "$MODEL_LABEL" \
            --conditions-json "$CONDITIONS_JSON" \
            --output-json "$OUTPUT_JSON" \
            --genomes-dir "$REPO_DIR/data/reference_genomes/fasta" \
            --annotations-dir "$REPO_DIR/data/reference_genomes/annotations" \
            --batch-size 4
elif [ "$MODEL_TYPE" = "throughput" ]; then
    THRU_TYPE="${2:-dense}"
    if [ "$THRU_TYPE" = "moe" ]; then
        CKPT="${3:?Usage: sbatch submit/eval.sh throughput moe <checkpoint_path> [config]}"
        CONFIG="${4:-$REPO_DIR/configs/config_100m_moe.yaml}"
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_throughput.py \
                --model-type moe --checkpoint "$CKPT" --config "$CONFIG" \
                --data-path "$DATA_PATH" --batch-size 4 --num-batches 50
    else
        srun apptainer exec --nv \
            --bind /global/scratch/users/junhohong2028 \
            --bind /global/scratch/users/zhongwang \
            "$CONTAINER_IMAGE" \
            python eval/eval_throughput.py \
                --model-type dense --data-path "$DATA_PATH" \
                --batch-size 4 --num-batches 50
    fi
elif [ "$MODEL_TYPE" = "experts" ]; then
    CKPT="${2:?Usage: sbatch submit/eval.sh experts <checkpoint_path> [config] [output_json]}"
    CONFIG="${3:-$REPO_DIR/configs/config_100m_moe.yaml}"
    OUTPUT_JSON="${4:-}"
    OUTPUT_FLAG=""
    if [ -n "$OUTPUT_JSON" ]; then
        OUTPUT_FLAG="--output-json $OUTPUT_JSON"
    fi
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval/eval_moe_experts.py \
            --data-path "$DATA_PATH" --checkpoint "$CKPT" --config "$CONFIG" \
            --batch-size 4 --num-batches 20 $OUTPUT_FLAG
elif [ "$MODEL_TYPE" = "moe" ]; then
    CKPT="${2:?Usage: sbatch submit/eval.sh moe <checkpoint_path> [config]}"
    CONFIG="${3:-$REPO_DIR/configs/config_100m_moe.yaml}"
    if [ ! -d "$CKPT" ]; then
        echo "ERROR: MoE checkpoint not found: $CKPT"
        exit 1
    fi
    srun apptainer exec --nv \
        --bind /global/scratch/users/junhohong2028 \
        --bind /global/scratch/users/zhongwang \
        "$CONTAINER_IMAGE" \
        python eval/eval_val_loss.py \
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
        python eval/eval_val_loss.py \
            --data-path "$DATA_PATH" \
            --model-type dense \
            --batch-size 4 \
            --limit-batches 20
fi

echo "Job finished: $(date)"
