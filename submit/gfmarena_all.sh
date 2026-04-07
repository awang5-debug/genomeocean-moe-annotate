#!/bin/bash
# Submit all gFMaReNa embedding alignment jobs.
# Submits 6 model pairs × 3 datasets = 18 SLURM jobs.
#
# Usage:
#   bash submit/gfmarena_all.sh          # submit all 18 jobs
#   bash submit/gfmarena_all.sh --dry-run  # print sbatch commands without submitting

set -euo pipefail

DRY_RUN=false
if [[ "${1:-}" == "--dry-run" ]]; then
    DRY_RUN=true
fi

DATASETS=(
    "/global/scratch/users/zhongwang/data_sampler/refseq/gtdb_25k.txt"
    "/global/scratch/users/zhongwang/data_sampler/refseq/hg38_25k.txt"
    "/global/scratch/users/zhongwang/data_sampler/refseq/viral_25k.txt"
)

PAIRS=(
    "dense_active dropout05"
    "dense_active scratch"
    "dropout05 scratch"
    "genomeocean dropout05"
    "genomeocean scratch"
    "genomeocean dense_active"
)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SUBMIT_SCRIPT="$SCRIPT_DIR/gfmarena.sh"

echo "Submitting gFMaReNa embedding alignment jobs..."
echo "================================================"

count=0
for pair in "${PAIRS[@]}"; do
    read -r model_a model_b <<< "$pair"
    for dataset in "${DATASETS[@]}"; do
        dataset_name=$(basename "$dataset" .txt)
        job_name="ea_${model_a}_${model_b}_${dataset_name}"
        if $DRY_RUN; then
            echo "[DRY RUN] sbatch --job-name=$job_name $SUBMIT_SCRIPT embed-align $model_a $model_b $dataset"
        else
            sbatch --job-name="$job_name" "$SUBMIT_SCRIPT" embed-align "$model_a" "$model_b" "$dataset"
        fi
        count=$((count + 1))
    done
done

echo "================================================"
echo "Submitted $count jobs."
