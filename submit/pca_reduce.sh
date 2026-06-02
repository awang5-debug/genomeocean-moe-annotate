#!/bin/bash
#SBATCH --job-name=pca_reduce
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=0:15:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit/pca_reduce.sh <input_npz> <output_npz> [n_components]

INPUT="${1:?Usage: sbatch submit/pca_reduce.sh <input_npz> <output_npz> [n_components]}"
OUTPUT="${2:?output_npz required}"
NCOMP="${3:-96}"

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

export PYTHONPATH="/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib:${PYTHONPATH:-}"
export APPTAINERENV_PYTHONPATH="$PYTHONPATH"
mkdir -p experiments/logs

cd "$REPO_DIR"
echo "Job started: $(date)"

srun apptainer exec --bind /global/scratch/users/junhohong2028 \
    "$CONTAINER_IMAGE" \
    python scripts/pca_reduce_fingerprints.py \
        --input "$INPUT" \
        --output "$OUTPUT" \
        --n-components "$NCOMP"

echo "Job finished: $(date)"
