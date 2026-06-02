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
export PILOT=${PILOT:-main}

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

# Phase B: annotation (depends on download completing)
echo ""
echo "--- Phase B: Annotation-first enrichment (after download) ---"

# Submit annotation jobs with dependency on download
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"
CONFIG_MOE="$REPO_DIR/configs/config_100m_moe.yaml"
RESULTS_DIR="$REPO_DIR/experiments/results/${PILOT}/specialization"
GENOME_DIR="$REPO_DIR/data/reference_genomes"
# Find latest non-"last" checkpoint for a given pilot/strategy
source "$REPO_DIR/submit/lib/checkpoints.sh"

CKPT_UPCYCLED=$(latest_ckpt dropout05)
CKPT_SCRATCH=$(latest_ckpt scratch)

source "$REPO_DIR/submit/lib/env.sh"

SRUN_GPU="srun apptainer exec --nv --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"
SRUN_CPU="srun apptainer exec --bind /global/scratch/users/junhohong2028 --bind /global/scratch/users/zhongwang $CONTAINER_IMAGE"

mkdir -p "$RESULTS_DIR/moe_upcycled/annotation" "$RESULTS_DIR/moe_scratch/annotation"

LOG_DIR="$REPO_DIR/experiments/logs/${PILOT}/specialization"
mkdir -p "$LOG_DIR"

DEP_ARG=""
if [ -n "$JOB_DOWNLOAD" ]; then
    DEP_ARG="--dependency=afterok:${JOB_DOWNLOAD}"
fi

JOB_ANN_UPC=$(sbatch --parsable \
    $DEP_ARG \
    --job-name="spec_annot_moe_upcycled" \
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
    --mode annotation \
    --checkpoint $CKPT_UPCYCLED \
    --config $CONFIG_MOE \
    --genome-dir $GENOME_DIR \
    --output-dir $RESULTS_DIR/moe_upcycled/annotation \
    --model-label moe_upcycled
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)")

JOB_ANN_SCR=$(sbatch --parsable \
    $DEP_ARG \
    --job-name="spec_annot_moe_scratch" \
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
    --mode annotation \
    --checkpoint $CKPT_SCRATCH \
    --config $CONFIG_MOE \
    --genome-dir $GENOME_DIR \
    --output-dir $RESULTS_DIR/moe_scratch/annotation \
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
$SRUN_CPU python scripts/generate_figures.py \
    --pilot ${PILOT} \
    --figures-dir $REPO_DIR/experiments/figures/${PILOT} \
    --paper-figures-dir $REPO_DIR/experiments/figures
echo "Job \$SLURM_JOB_NAME finished: \$(date)"
WRAP
)")

echo "  Analyze:   $JOB_ANALYZE (depends on $ALL_DEPS)"

echo ""
echo "=== All jobs submitted ==="
echo "Pipeline:"
echo "  Phase A (parallel):    $JOB_UNSUP_UPC, $JOB_UNSUP_SCR"
echo "  Download (parallel):   $JOB_DOWNLOAD"
echo "  Phase B annotation:     $JOB_ANN_UPC, $JOB_ANN_SCR"
echo "  Analyze (after all):   $JOB_ANALYZE"
echo ""
echo "Monitor: squeue -u \$USER"
echo "Results: $RESULTS_DIR/"
