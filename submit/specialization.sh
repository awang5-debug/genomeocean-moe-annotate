#!/bin/bash
# submit_specialization.sh — Submit expert specialization analysis jobs.
#
# Usage:
#   bash submit/specialization.sh unsupervised <model_label>  # Phase A: GPU, training data
#   bash submit/specialization.sh download                    # Download reference genomes (CPU)
#   bash submit/specialization.sh annotation <model_label>    # Phase B2 (primary): GPU, annotation-first enrichment
#   bash submit/specialization.sh analyze                     # CPU analysis + figures
#
# Model labels: moe_upcycled, moe_scratch

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
DATA_PATH="/global/scratch/users/junhohong2028/data_1024/forward/genome_1024"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"

# Pilot selection: PILOT=pilot2 bash submit/specialization.sh ...
PILOT=${PILOT:-main}

# Find latest non-"last" checkpoint for a given pilot/strategy
source "$REPO_DIR/submit/lib/checkpoints.sh"

CKPT_UPCYCLED=$(latest_ckpt dropout05)
CKPT_SCRATCH=$(latest_ckpt scratch)

echo "Using PILOT=$PILOT"
echo "  Upcycled ckpt: $CKPT_UPCYCLED"
echo "  Scratch ckpt:  $CKPT_SCRATCH"

RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}/specialization"
GENOME_DIR="$REPO_DIR/data/reference_genomes"

# Environment setup
source "$REPO_DIR/submit/lib/env.sh"

SRUN_GPU="srun apptainer exec --nv --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"
SRUN_CPU="srun apptainer exec --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"

LOG_DIR="$REPO_DIR/experiments/logs/${PILOT}/specialization"
mkdir -p "$LOG_DIR"

resolve_checkpoint() {
    local model_label="$1"
    case "$model_label" in
        moe_upcycled) echo "$CKPT_UPCYCLED" ;;
        moe_scratch)  echo "$CKPT_SCRATCH" ;;
        *) echo "ERROR: Unknown model label: $model_label" >&2; exit 1 ;;
    esac
}

submit_gpu_job() {
    local job_name="$1"
    local script_body="$2"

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
        --output="$LOG_DIR/%x_%j.out" \
        --error="$LOG_DIR/%x_%j.err" \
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

submit_cpu_job() {
    local job_name="$1"
    local script_body="$2"
    local mem="${3:-32G}"
    local time="${4:-1:00:00}"

    sbatch --parsable \
        --job-name="$job_name" \
        --account=pc_jgiga \
        --partition=lr7 \
        --qos=lr_normal \
        --nodes=1 \
        --ntasks=1 \
        --cpus-per-task=4 \
        --mem="$mem" \
        --time="$time" \
        --output="$LOG_DIR/%x_%j.out" \
        --error="$LOG_DIR/%x_%j.err" \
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

# Main dispatch
TASK="${1:-}"
MODEL_LABEL="${2:-}"

case "$TASK" in
    unsupervised)
        if [ -z "$MODEL_LABEL" ]; then
            echo "Usage: bash submit/specialization.sh unsupervised <model_label>"
            exit 1
        fi
        CKPT=$(resolve_checkpoint "$MODEL_LABEL")
        OUT_DIR="$RESULTS_DIR/$MODEL_LABEL/unsupervised"
        mkdir -p "$OUT_DIR"

        JOB_ID=$(submit_gpu_job "spec_unsup_${MODEL_LABEL}" \
            "$SRUN_GPU python eval/eval_expert_specialization.py \
                --mode unsupervised \
                --checkpoint $CKPT \
                --config $CONFIG_MOE \
                --data-path $DATA_PATH \
                --batch-size 4 --num-batches 200 \
                --output-dir $OUT_DIR \
                --model-label $MODEL_LABEL")
        echo "Submitted unsupervised job for $MODEL_LABEL: $JOB_ID"
        ;;

    download)
        JOB_ID=$(submit_cpu_job "spec_download" \
            "bash scripts/download_reference_genomes.sh && \
             $SRUN_CPU python scripts/preprocess_annotations.py \
                --gff-dir $GENOME_DIR/gff3 \
                --output-dir $GENOME_DIR/annotations" \
            "8G" "1:00:00")
        echo "Submitted download job: $JOB_ID"
        ;;


    annotation)
        if [ -z "$MODEL_LABEL" ]; then
            echo "Usage: bash submit/specialization.sh annotation <model_label>"
            exit 1
        fi
        CKPT=$(resolve_checkpoint "$MODEL_LABEL")
        OUT_DIR="$RESULTS_DIR/$MODEL_LABEL/annotation"
        mkdir -p "$OUT_DIR"

        PURITY="${PURITY:-0.8}"
        EXTRA_FLAGS=""
        if [ "${SAVE_PER_TOKEN:-0}" = "1" ]; then
            EXTRA_FLAGS="--save-per-token"
        fi

        JOB_ID=$(submit_gpu_job "spec_annot_${MODEL_LABEL}" \
            "$SRUN_GPU python eval/eval_expert_specialization.py \
                --mode annotation \
                --checkpoint $CKPT \
                --config $CONFIG_MOE \
                --genome-dir $GENOME_DIR \
                --seq-length 1024 \
                --purity-threshold $PURITY \
                $EXTRA_FLAGS \
                --output-dir $OUT_DIR \
                --model-label $MODEL_LABEL")
        echo "Submitted annotation job for $MODEL_LABEL: $JOB_ID"
        ;;

    classify)
        if [ -z "$MODEL_LABEL" ]; then
            echo "Usage: bash submit/specialization.sh classify <model_label>"
            exit 1
        fi
        ANALYSIS_DIR="$RESULTS_DIR/analysis"
        mkdir -p "$ANALYSIS_DIR"

        JOB_ID=$(submit_cpu_job "spec_classify_${MODEL_LABEL}" \
            "$SRUN_CPU python scripts/classify_routing.py \
                --model $MODEL_LABEL \
                --results-dir $RESULTS_DIR \
                --output-dir $ANALYSIS_DIR" \
            "128G" "2:00:00")
        echo "Submitted classify job for $MODEL_LABEL: $JOB_ID"
        ;;

    visualize)
        if [ -z "$MODEL_LABEL" ]; then
            echo "Usage: bash submit/specialization.sh visualize <model_label>"
            exit 1
        fi
        ANALYSIS_DIR="$RESULTS_DIR/analysis"
        mkdir -p "$ANALYSIS_DIR"

        JOB_ID=$(submit_cpu_job "spec_viz_${MODEL_LABEL}" \
            "$SRUN_CPU python scripts/plot_routing_fingerprints.py \
                --model $MODEL_LABEL \
                --results-dir $RESULTS_DIR \
                --output-dir $ANALYSIS_DIR" \
            "64G" "2:00:00")
        echo "Submitted visualize job for $MODEL_LABEL: $JOB_ID"
        ;;

    analyze)
        JOB_ID=$(submit_cpu_job "spec_analyze" \
            "$SRUN_CPU python scripts/analyze_specialization.py \
                --results-dir $RESULTS_DIR \
                --output-dir $RESULTS_DIR && \
             $SRUN_CPU python scripts/generate_figures.py \
                --pilot ${PILOT} \
                --figures-dir experiments/figures \
                --paper-figures-dir experiments/figures" \
            "32G" "1:00:00")
        echo "Submitted analysis job: $JOB_ID"
        ;;

    *)
        echo "Usage: bash submit/specialization.sh {unsupervised|download|annotation|classify|analyze} [model_label]"
        echo ""
        echo "  unsupervised <model>  Phase A: GPU inference on training data"
        echo "  download              Download reference genomes (CPU)"
        echo "  annotation <model>    Phase B2 (primary): GPU annotation-first enrichment"
        echo "                        Env: PURITY=0.8  SAVE_PER_TOKEN=1"
        echo "  classify <model>      GPU: classify tokens by routing fingerprint (LR + XGBoost)"
        echo "  analyze               CPU analysis + figure generation"
        echo ""
        echo "Model labels: moe_upcycled, moe_scratch"
        exit 1
        ;;
esac
