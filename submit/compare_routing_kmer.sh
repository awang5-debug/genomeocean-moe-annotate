#!/bin/bash
#SBATCH --job-name=routing_vs_kmer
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

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

export HF_HOME="/global/scratch/users/junhohong2028/genomeocean_moe/.cache/huggingface"
export TMPDIR="/global/scratch/users/junhohong2028/genomeocean_moe/.tmp"
export PYTHONPATH="/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib:${PYTHONPATH:-}"
export APPTAINERENV_PYTHONPATH="$PYTHONPATH"
mkdir -p "$TMPDIR" experiments/logs

echo "========================================="
echo "Routing Fingerprints vs K-mer Comparison"
echo "========================================="
echo "Job started: $(date)"

cd "$REPO_DIR"

FP="experiments/results/lr_match/routing_fingerprints_strand_corrected/moe_upcycled_fingerprints.npz"
META="experiments/results/lr_match/routing_fingerprints_strand_corrected/moe_upcycled_metadata.json"

srun apptainer exec \
    --bind /global/scratch/users/junhohong2028 \
    "$CONTAINER_IMAGE" \
    python scripts/compare_routing_vs_kmer.py \
        --fingerprints "$FP" \
        --metadata "$META" \
        --fasta-dir data/reference_genomes/fasta \
        --gff-dir data/reference_genomes/gff3 \
        --output-dir experiments/results/lr_match/routing_vs_kmer

echo "Job finished: $(date)"
