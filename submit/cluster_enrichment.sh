#!/bin/bash
#SBATCH --job-name=cog_enrich
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=0:30:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# Per-cluster functional enrichment (hypergeometric + BH-FDR) on the Leiden clustering
# of strand-corrected lr_match routing fingerprints.
#
# Usage:
#   sbatch submit/cluster_enrichment.sh <gene_clusters.json> <cluster_col> <output_dir> \
#     [ontology] [extra_args...]
# ontology: cog (default), pfam, kegg_pathway, kegg_ko
# extra_args: forwarded verbatim (e.g. --shuffle-clusters --min-category-size 10)

GC="${1:-experiments/results/lr_match/clusters_leiden_full_low/gene_clusters.json}"
CLUSTER_COL="${2:-cluster_leiden_res0.10}"
OUTPUT="${3:-experiments/results/lr_match/cog_enrichment_leiden_full_low_res0.1}"
ONTOLOGY="${4:-cog}"
shift 4 2>/dev/null || true
EXTRA_ARGS=("$@")
EMAPPER="experiments/results/lr_match/eggnog/moe_upcycled.emapper.annotations"

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
CONTAINER_IMAGE="$REPO_DIR/nemo_25.09.sif"

export PYTHONPATH="/global/scratch/users/junhohong2028/genomeocean_moe/.local/lib:${PYTHONPATH:-}"
export APPTAINERENV_PYTHONPATH="$PYTHONPATH"
mkdir -p experiments/logs

cd "$REPO_DIR"
echo "Job started: $(date)"
echo "  gene-clusters: $GC"
echo "  cluster-col:   $CLUSTER_COL"
echo "  emapper:       $EMAPPER"
echo "  output-dir:    $OUTPUT"
echo "  ontology:      $ONTOLOGY"
echo "  extra-args:    ${EXTRA_ARGS[*]}"

srun apptainer exec --bind /global/scratch/users/junhohong2028 \
    "$CONTAINER_IMAGE" \
    python scripts/cluster_cog_enrichment.py \
        --gene-clusters "$GC" \
        --cluster-col "$CLUSTER_COL" \
        --emapper "$EMAPPER" \
        --gff-dir data/reference_genomes/gff3 \
        --output-dir "$OUTPUT" \
        --ontology "$ONTOLOGY" \
        "${EXTRA_ARGS[@]}"

echo "Job finished: $(date)"
