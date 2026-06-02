#!/bin/bash
#SBATCH --job-name=cluster_rfp
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=2:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Usage:
#   sbatch submit/cluster.sh <fingerprints> <metadata> <output_dir> [umap_dim] [extra_args...]
#
# Examples:
#   # Tier 1: leaf HDBSCAN + Hellinger transform
#   sbatch submit/cluster.sh fp.npz meta.json out 15 \
#       --transform hellinger --hdbscan-method leaf --hdbscan-min-cluster 20 --no-kmeans
#
#   # Tier 2: CLR + Leiden multi-resolution
#   sbatch submit/cluster.sh fp.npz meta.json out 15 \
#       --transform clr --method leiden --leiden-resolutions 0.2,0.5,1.0,2.0,5.0 --no-kmeans

FP="${1:?Usage: sbatch submit/cluster.sh <fingerprints> <metadata> <output_dir> [umap_dim] [extra_args]}"
META="${2:?metadata required}"
OUTPUT_DIR="${3:?output_dir required}"
UMAP_DIM="${4:-15}"
shift 4 || true
EXTRA_ARGS="$@"

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

export HF_HOME="/global/scratch/users/junhohong2028/genomeocean_moe/.cache/huggingface"
export TMPDIR="/global/scratch/users/junhohong2028/genomeocean_moe/.tmp"
export PYTHONPATH="/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib:${PYTHONPATH:-}"
export APPTAINERENV_PYTHONPATH="$PYTHONPATH"
mkdir -p "$TMPDIR" experiments/logs

echo "========================================="
echo "Routing Fingerprint Clustering (CPU)"
echo "========================================="
echo "Job started: $(date)"
echo "Output: $OUTPUT_DIR"
echo "Extra args: $EXTRA_ARGS"

cd "$REPO_DIR"

srun apptainer exec \
    --bind /global/scratch/users/junhohong2028 \
    "$CONTAINER_IMAGE" \
    python scripts/cluster_routing_fingerprints.py \
        --fingerprints "$FP" \
        --metadata "$META" \
        --output-dir "$OUTPUT_DIR" \
        --umap-dim "$UMAP_DIM" \
        --k-min 3 --k-max 30 \
        $EXTRA_ARGS

echo "Job finished: $(date)"
