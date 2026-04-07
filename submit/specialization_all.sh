#!/bin/bash
# submit_specialization_all.sh — Submit the full specialization pipeline with
# SLURM job dependencies.
#
# DAG:
#   JOB_UNSUP_UPC + JOB_UNSUP_SCR + JOB_DOWNLOAD   (all parallel)
#         |                              |
#         |                   JOB_ANN_UPC + JOB_ANN_SCR
#         |                              |
#                     JOB_ANALYZE (after all above)
#
# Usage:
#   bash submit/specialization_all.sh

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
cd "$REPO_DIR"

# Inherit PILOT from environment (default: pilot1)
export PILOT=${PILOT:-pilot1}

echo "=== Expert Specialization Pipeline (PILOT=$PILOT) ==="
echo ""

# Phase A: unsupervised (no dependencies)
echo "--- Phase A: Unsupervised inference ---"
JOB_UNSUP_UPC=$(bash submit/specialization.sh unsupervised moe_upcycled | tail -1 | grep -oP '\d+')
JOB_UNSUP_SCR=$(bash submit/specialization.sh unsupervised moe_scratch | tail -1 | grep -oP '\d+')
echo "  Upcycled:  $JOB_UNSUP_UPC"
echo "  Scratch:   $JOB_UNSUP_SCR"

# Download reference genomes (skip if already present)
echo ""
echo "--- Download reference genomes ---"
if [ -d "$GENOME_DIR/annotations" ] && [ -d "$GENOME_DIR/gff3" ] && [ -d "$GENOME_DIR/fasta" ]; then
    echo "  Skipped: reference genomes already exist at $GENOME_DIR"
    JOB_DOWNLOAD=""
else
    JOB_DOWNLOAD=$(bash submit/specialization.sh download | tail -1 | grep -oP '\d+')
    echo "  Download:  $JOB_DOWNLOAD"
fi

# Phase B: discovery (depends on download completing)
echo ""
echo "--- Phase B: Segment discovery (after download) ---"

# Submit discovery jobs with dependency on download
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"
RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}/specialization"
GENOME_DIR="$REPO_DIR/data/reference_genomes"
# Find latest non-"last" checkpoint for a given pilot/strategy
latest_ckpt() {
    ls -d "$SCRATCH_DIR/outputs/${PILOT}_${1}/stage1"/step-step=* 2>/dev/null \
        | grep -v 'last' | sort -t= -k3 -n | tail -1
}

CKPT_UPCYCLED=$(latest_ckpt dropout05)
CKPT_SCRATCH=$(latest_ckpt scratch)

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
ENV_SETUP="${ENV_SETUP//SCRATCH_DIR/$SCRATCH_DIR}"

SRUN_GPU="srun apptainer exec --nv --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"
SRUN_CPU="srun apptainer exec --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"

mkdir -p "$RESULTS_DIR/moe_upcycled/discovery" "$RESULTS_DIR/moe_scratch/discovery"

LOG_DIR="$REPO_DIR/experiments/logs/${PILOT}/specialization"
mkdir -p "$LOG_DIR"

DEP_ARG=""
if [ -n "$JOB_DOWNLOAD" ]; then
    DEP_ARG="--dependency=afterok:${JOB_DOWNLOAD}"
fi

JOB_ANN_UPC=$(sbatch --parsable \
    $DEP_ARG \
    --job-name="spec_disc_moe_upcycled" \
    --account=pc_jgiga --partition=es1 --qos=es_normal \
    --nodes=1 --ntasks=1 --cpus-per-task=16 --gres=gpu:A40:1 --mem=64G --time=1:00:00 \
    --output="$LOG_DIR/%x_%j.out" \
    --error="$LOG_DIR/%x_%j.err" \
    --wrap "$(cat <<WRAP
#!/bin/bash
set -euo pipefail
cd $REPO_DIR
$ENV_SETUP
echo "Job \$SLURM_JOB_NAME started: \$(date)"
$SRUN_GPU python eval/eval_expert_specialization.py \
    --mode discovery \
    --checkpoint $CKPT_UPCYCLED \
    --config $CONFIG_MOE \
    --genome-dir $GENOME_DIR \
    --output-dir $RESULTS_DIR/moe_upcycled/discovery \
    --model-label moe_upcycled
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)")

JOB_ANN_SCR=$(sbatch --parsable \
    $DEP_ARG \
    --job-name="spec_disc_moe_scratch" \
    --account=pc_jgiga --partition=es1 --qos=es_normal \
    --nodes=1 --ntasks=1 --cpus-per-task=16 --gres=gpu:A40:1 --mem=64G --time=1:00:00 \
    --output="$LOG_DIR/%x_%j.out" \
    --error="$LOG_DIR/%x_%j.err" \
    --wrap "$(cat <<WRAP
#!/bin/bash
set -euo pipefail
cd $REPO_DIR
$ENV_SETUP
echo "Job \$SLURM_JOB_NAME started: \$(date)"
$SRUN_GPU python eval/eval_expert_specialization.py \
    --mode discovery \
    --checkpoint $CKPT_SCRATCH \
    --config $CONFIG_MOE \
    --genome-dir $GENOME_DIR \
    --output-dir $RESULTS_DIR/moe_scratch/discovery \
    --model-label moe_scratch
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)")

echo "  Upcycled:  $JOB_ANN_UPC (depends on ${JOB_DOWNLOAD:-none})"
echo "  Scratch:   $JOB_ANN_SCR (depends on ${JOB_DOWNLOAD:-none})"


# Analysis: depends on ALL previous jobs
echo ""
echo "--- Analysis + figures (after all above) ---"
ALL_DEPS="${JOB_UNSUP_UPC}:${JOB_UNSUP_SCR}:${JOB_ANN_UPC}:${JOB_ANN_SCR}"

JOB_ANALYZE=$(sbatch --parsable \
    --dependency=afterok:${ALL_DEPS} \
    --job-name="spec_analyze" \
    --account=pc_jgiga --partition=lr7 --qos=lr_normal \
    --nodes=1 --ntasks=1 --cpus-per-task=4 --mem=32G --time=1:00:00 \
    --output="$LOG_DIR/%x_%j.out" \
    --error="$LOG_DIR/%x_%j.err" \
    --wrap "$(cat <<WRAP
#!/bin/bash
set -euo pipefail
cd $REPO_DIR
$ENV_SETUP
echo "Job \$SLURM_JOB_NAME started: \$(date)"
$SRUN_CPU python scripts/analyze_specialization.py \
    --results-dir $RESULTS_DIR \
    --output-dir $RESULTS_DIR
$SRUN_CPU python scripts/analyze_expert_routing.py \
    --results-dir $RESULTS_DIR \
    --output-dir $RESULTS_DIR/analysis
$SRUN_CPU python scripts/generate_figures.py \
    --results-dir $RESULTS_DIR \
    --gfmarena-dir $REPO_DIR/experiments/gfmarena/${PILOT} \
    --figures-dir $REPO_DIR/experiments/figures/${PILOT} \
    --paper-figures-dir $REPO_DIR/paper/figures
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)")

echo "  Analyze:   $JOB_ANALYZE (depends on $ALL_DEPS)"

echo ""
echo "=== All jobs submitted ==="
echo "Pipeline:"
echo "  Phase A (parallel):    $JOB_UNSUP_UPC, $JOB_UNSUP_SCR"
echo "  Download (parallel):   $JOB_DOWNLOAD"
echo "  Phase B discovery:     $JOB_ANN_UPC, $JOB_ANN_SCR"
echo "  Analyze (after all):   $JOB_ANALYZE"
echo ""
echo "Monitor: squeue -u \$USER"
echo "Results: $RESULTS_DIR/"
