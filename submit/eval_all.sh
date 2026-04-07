#!/bin/bash
# submit_eval_all.sh — Submit all evaluation SLURM jobs with correct final checkpoints.
#
# Usage:
#   bash submit/eval_all.sh all          # Submit all 10 jobs
#   bash submit/eval_all.sh val_loss     # Submit 4 val_loss jobs
#   bash submit/eval_all.sh experts      # Submit 2 expert analysis jobs
#   bash submit/eval_all.sh throughput   # Submit 4 throughput jobs
#
# All jobs write JSON results to experiments/results/<eval_type>/<model_label>.json

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

# Pilot selection: PILOT=pilot2 bash submit/eval_all.sh ...
PILOT=${PILOT:-pilot1}

# Find latest checkpoint for a given pilot/strategy
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1
}

CKPT_DENSE_ACTIVE=$(latest_ckpt dense_active)
CKPT_UPCYCLED=$(latest_ckpt dropout05)
CKPT_SCRATCH=$(latest_ckpt scratch)

echo "Using PILOT=$PILOT"
echo "  Dense-active ckpt: $CKPT_DENSE_ACTIVE"
echo "  Upcycled ckpt:     $CKPT_UPCYCLED"
echo "  Scratch ckpt:      $CKPT_SCRATCH"

# Configs
CONFIG_DENSE_ACTIVE="$REPO_DIR/configs/config_100m_dense_active.yaml"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"

# Results directories
RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}"
mkdir -p "$RESULTS_DIR/val_loss" "$RESULTS_DIR/experts" "$RESULTS_DIR/throughput"

# Log directories
LOG_BASE="$REPO_DIR/experiments/logs"
LOG_PILOT_EVAL="$LOG_BASE/${PILOT}/eval"
LOG_BL_VAL="$LOG_BASE/baselines/val_loss"
LOG_BL_TPUT="$LOG_BASE/baselines/throughput"
mkdir -p "$LOG_PILOT_EVAL" "$LOG_BL_VAL" "$LOG_BL_TPUT"

# Environment setup (shared across all jobs)
ENV_SETUP=$(cat <<'ENVEOF'
export HF_HOME="SCRATCH_DIR/.cache/huggingface"
export TRANSFORMERS_CACHE="$HF_HOME"
export TORCH_HOME="SCRATCH_DIR/.cache/torch"
export TMPDIR="SCRATCH_DIR/.tmp"
export APPTAINER_TMPDIR="$TMPDIR"
export APPTAINER_CACHEDIR="SCRATCH_DIR/.apptainer_cache"
export APPTAINERENV_HF_HOME="$HF_HOME"
export APPTAINERENV_TRANSFORMERS_CACHE="$HF_HOME"
export APPTAINERENV_TORCH_HOME="$TORCH_HOME"
export APPTAINERENV_TMPDIR="$TMPDIR"
mkdir -p "$HF_HOME" "$TORCH_HOME" "$TMPDIR" "$APPTAINER_CACHEDIR"
ENVEOF
)
# Replace SCRATCH_DIR placeholder
ENV_SETUP="${ENV_SETUP//SCRATCH_DIR/$SCRATCH_DIR}"

SRUN_PREFIX="srun apptainer exec --nv --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"

submit_job() {
    local job_name="$1"
    local script_body="$2"
    local log_dir="${3:-$LOG_PILOT_EVAL}"

    sbatch --parsable \
        --job-name="$job_name" \
        --account=pc_jgiga \
        --partition=es1 \
        --qos=es_normal \
        --nodes=1 \
        --ntasks=1 \
        --cpus-per-task=16 \
        --gres=gpu:A40:1 \
        --mem=64G \
        --time=1:00:00 \
        --output="$log_dir/%x_%j.out" \
        --error="$log_dir/%x_%j.err" \
        --wrap "$(cat <<WRAP
#!/bin/bash
set -euo pipefail
cd $REPO_DIR
$ENV_SETUP
echo "Job \$SLURM_JOB_NAME started: \$(date)"
$script_body
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)"
}

submit_val_loss() {
    echo "=== Submitting val_loss jobs ==="

    # Dense 100M (HF model)
    submit_job "eval_val_dense100m" \
        "$SRUN_PREFIX python eval/eval_val_loss.py \
            --model-type dense \
            --model DOEJGI/GenomeOcean-100M \
            --data-path $DATA_PATH \
            --batch-size 4 --limit-batches 20 \
            --output-json $RESULTS_DIR/val_loss/dense_100m.json" \
        "$LOG_BL_VAL"

    # Dense 200M (active-param matched, uses MoE loader with 1 expert)
    submit_job "eval_val_dense200m" \
        "$SRUN_PREFIX python eval/eval_val_loss.py \
            --model-type moe \
            --checkpoint $CKPT_DENSE_ACTIVE \
            --config $CONFIG_DENSE_ACTIVE \
            --data-path $DATA_PATH \
            --batch-size 4 --limit-batches 20 \
            --output-json $RESULTS_DIR/val_loss/dense_200m.json" \
        "$LOG_BL_VAL"

    # MoE Upcycled (dropout)
    submit_job "eval_val_upcycled" \
        "$SRUN_PREFIX python eval/eval_val_loss.py \
            --model-type moe \
            --checkpoint $CKPT_UPCYCLED \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --limit-batches 20 \
            --output-json $RESULTS_DIR/val_loss/moe_upcycled.json"

    # MoE Scratch
    submit_job "eval_val_scratch" \
        "$SRUN_PREFIX python eval/eval_val_loss.py \
            --model-type moe \
            --checkpoint $CKPT_SCRATCH \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --limit-batches 20 \
            --output-json $RESULTS_DIR/val_loss/moe_scratch.json"
}

submit_experts() {
    echo "=== Submitting expert analysis jobs ==="

    # MoE Upcycled
    submit_job "eval_exp_upcycled" \
        "$SRUN_PREFIX python eval/eval_moe_experts.py \
            --checkpoint $CKPT_UPCYCLED \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 20 \
            --output-json $RESULTS_DIR/experts/moe_upcycled.json"

    # MoE Scratch
    submit_job "eval_exp_scratch" \
        "$SRUN_PREFIX python eval/eval_moe_experts.py \
            --checkpoint $CKPT_SCRATCH \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 20 \
            --output-json $RESULTS_DIR/experts/moe_scratch.json"
}

submit_throughput() {
    echo "=== Submitting throughput jobs ==="

    # Dense 100M
    submit_job "eval_tput_dense100m" \
        "$SRUN_PREFIX python eval/eval_throughput.py \
            --model-type dense \
            --model DOEJGI/GenomeOcean-100M \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 50 \
            --output-json $RESULTS_DIR/throughput/dense_100m.json" \
        "$LOG_BL_TPUT"

    # Dense 200M
    submit_job "eval_tput_dense200m" \
        "$SRUN_PREFIX python eval/eval_throughput.py \
            --model-type moe \
            --checkpoint $CKPT_DENSE_ACTIVE \
            --config $CONFIG_DENSE_ACTIVE \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 50 \
            --output-json $RESULTS_DIR/throughput/dense_200m.json" \
        "$LOG_BL_TPUT"

    # MoE Upcycled
    submit_job "eval_tput_upcycled" \
        "$SRUN_PREFIX python eval/eval_throughput.py \
            --model-type moe \
            --checkpoint $CKPT_UPCYCLED \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 50 \
            --output-json $RESULTS_DIR/throughput/moe_upcycled.json"

    # MoE Scratch
    submit_job "eval_tput_scratch" \
        "$SRUN_PREFIX python eval/eval_throughput.py \
            --model-type moe \
            --checkpoint $CKPT_SCRATCH \
            --config $CONFIG_MOE \
            --data-path $DATA_PATH \
            --batch-size 4 --num-batches 50 \
            --output-json $RESULTS_DIR/throughput/moe_scratch.json"
}

# Main dispatch
TASK="${1:-all}"
case "$TASK" in
    val_loss)    submit_val_loss ;;
    experts)     submit_experts ;;
    throughput)  submit_throughput ;;
    all)
        submit_val_loss
        submit_experts
        submit_throughput
        echo ""
        echo "=== All 10 jobs submitted ==="
        echo "Monitor with: squeue -u \$USER"
        echo "Results will appear in: $RESULTS_DIR/"
        ;;
    *)
        echo "Usage: bash submit/eval_all.sh {all|val_loss|experts|throughput}"
        exit 1
        ;;
esac
