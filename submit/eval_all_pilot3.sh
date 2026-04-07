#!/bin/bash
# Run ALL evaluations for pilot3 checkpoints.
# Usage: bash submit/eval_all_pilot3.sh
#
# Submits jobs for:
#   - Val loss (MoE-Upcycled, MoE-Scratch, GO-100M, GO-500M)
#   - Expert utilization (MoE models)
#   - Downstream probing (all 4 models)
#   - Propose-and-fold (all 4 models)
#   - Segment discovery + annotation crossref (MoE models)

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SCRATCH_DIR="/global/scratch/users/junhohong2028/genomeocean_moe"
CONFIG="$REPO_DIR/configs/config_100m_moe.yaml"

# --- Checkpoint paths (UPDATE THESE when pilot3 finishes) ---
CKPT_UPCYCLED="$SCRATCH_DIR/outputs/pilot3_dropout05/stage1/step-step=49999"
CKPT_SCRATCH="$SCRATCH_DIR/outputs/pilot3_scratch/stage1/step-step=49999"

# Verify checkpoints exist
for ckpt in "$CKPT_UPCYCLED" "$CKPT_SCRATCH"; do
    if [ ! -d "$ckpt" ]; then
        echo "ERROR: Checkpoint not found: $ckpt"
        echo "Update the checkpoint paths in this script after pilot3 completes."
        exit 1
    fi
done

cd "$REPO_DIR"
export PILOT=pilot3
echo "Submitting all pilot3 evaluations..."

LOG_BASE="$REPO_DIR/experiments/logs"
LOG_P3_EVAL="$LOG_BASE/pilot3/eval"
LOG_P3_DS="$LOG_BASE/pilot3/downstream"
LOG_P3_PF="$LOG_BASE/pilot3/propose_fold"
LOG_P3_SPEC="$LOG_BASE/pilot3/specialization"
LOG_BL_VAL="$LOG_BASE/baselines/val_loss"
LOG_BL_DS="$LOG_BASE/baselines/downstream"
LOG_BL_PF="$LOG_BASE/baselines/propose_fold"
mkdir -p "$LOG_P3_EVAL" "$LOG_P3_DS" "$LOG_P3_PF" "$LOG_P3_SPEC" \
         "$LOG_BL_VAL" "$LOG_BL_DS" "$LOG_BL_PF"

# --- 1. Val loss ---
echo "=== Val Loss ==="
sbatch --job-name=p3_val_upcycled --time=1:00:00 \
    --output="$LOG_P3_EVAL/%x_%j.out" --error="$LOG_P3_EVAL/%x_%j.err" \
    submit/eval.sh moe "$CKPT_UPCYCLED"
sbatch --job-name=p3_val_scratch --time=1:00:00 \
    --output="$LOG_P3_EVAL/%x_%j.out" --error="$LOG_P3_EVAL/%x_%j.err" \
    submit/eval.sh moe "$CKPT_SCRATCH"
sbatch --job-name=p3_val_go100m --time=1:00:00 \
    --output="$LOG_BL_VAL/%x_%j.out" --error="$LOG_BL_VAL/%x_%j.err" \
    submit/eval.sh dense
sbatch --job-name=p3_val_go500m --time=1:00:00 \
    --output="$LOG_BL_VAL/%x_%j.out" --error="$LOG_BL_VAL/%x_%j.err" \
    submit/eval.sh val_loss_500m

# --- 2. Expert utilization ---
echo "=== Expert Utilization ==="
sbatch --job-name=p3_experts_upcycled --time=1:00:00 \
    --output="$LOG_P3_EVAL/%x_%j.out" --error="$LOG_P3_EVAL/%x_%j.err" \
    submit/eval.sh experts "$CKPT_UPCYCLED"
sbatch --job-name=p3_experts_scratch --time=1:00:00 \
    --output="$LOG_P3_EVAL/%x_%j.out" --error="$LOG_P3_EVAL/%x_%j.err" \
    submit/eval.sh experts "$CKPT_SCRATCH"

# --- 3. Downstream probing ---
echo "=== Downstream Probing ==="
sbatch --job-name=p3_ds_go100m --time=2:00:00 \
    --output="$LOG_BL_DS/%x_%j.out" --error="$LOG_BL_DS/%x_%j.err" \
    submit/eval.sh downstream dense DOEJGI/GenomeOcean-100M go_100m
sbatch --job-name=p3_ds_go500m --time=2:00:00 \
    --output="$LOG_BL_DS/%x_%j.out" --error="$LOG_BL_DS/%x_%j.err" \
    submit/eval.sh downstream dense DOEJGI/GenomeOcean-500M go_500m
sbatch --job-name=p3_ds_upcycled --time=2:00:00 \
    --output="$LOG_P3_DS/%x_%j.out" --error="$LOG_P3_DS/%x_%j.err" \
    submit/eval.sh downstream moe "$CKPT_UPCYCLED" moe_upcycled
sbatch --job-name=p3_ds_scratch --time=2:00:00 \
    --output="$LOG_P3_DS/%x_%j.out" --error="$LOG_P3_DS/%x_%j.err" \
    submit/eval.sh downstream moe "$CKPT_SCRATCH" moe_scratch

# --- 4. Propose-and-fold ---
echo "=== Propose-and-Fold ==="
sbatch --job-name=p3_pf_go100m --time=4:00:00 --gres=gpu:A40:1 \
    --output="$LOG_BL_PF/%x_%j.out" --error="$LOG_BL_PF/%x_%j.err" \
    submit/eval.sh propose-fold dense DOEJGI/GenomeOcean-100M go_100m
sbatch --job-name=p3_pf_go500m --time=4:00:00 --gres=gpu:A40:1 \
    --output="$LOG_BL_PF/%x_%j.out" --error="$LOG_BL_PF/%x_%j.err" \
    submit/eval.sh propose-fold dense DOEJGI/GenomeOcean-500M go_500m
sbatch --job-name=p3_pf_upcycled --time=4:00:00 --gres=gpu:A40:1 \
    --output="$LOG_P3_PF/%x_%j.out" --error="$LOG_P3_PF/%x_%j.err" \
    submit/eval.sh propose-fold moe "$CKPT_UPCYCLED" moe_upcycled
sbatch --job-name=p3_pf_scratch --time=4:00:00 --gres=gpu:A40:1 \
    --output="$LOG_P3_PF/%x_%j.out" --error="$LOG_P3_PF/%x_%j.err" \
    submit/eval.sh propose-fold moe "$CKPT_SCRATCH" moe_scratch

# --- 5. Segment discovery (MoE only) ---
echo "=== Segment Discovery ==="
PILOT=pilot3 sbatch --job-name=p3_spec_upcycled --time=2:00:00 submit/specialization.sh "$CKPT_UPCYCLED" moe_upcycled
PILOT=pilot3 sbatch --job-name=p3_spec_scratch --time=2:00:00 submit/specialization.sh "$CKPT_SCRATCH" moe_scratch

echo ""
echo "All jobs submitted. Monitor with: squeue -u \$USER"
echo ""
echo "After segment discovery completes, run annotation cross-reference:"
echo "  python scripts/analyze_annotation_crossref.py \\"
echo "    --segments-dir experiments/results/pilot3/specialization/moe_upcycled/discovery \\"
echo "    --annotations-dir data/reference_genomes/annotations \\"
echo "    --output-dir experiments/results/pilot3/annotation_crossref/moe_upcycled \\"
echo "    --layers 3 5 7 9"
