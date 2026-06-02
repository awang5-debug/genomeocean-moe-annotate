#!/bin/bash
#SBATCH --job-name=eggnog_annot
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --time=12:00:00
#SBATCH --output=experiments/logs/%x_%j.out
#SBATCH --error=experiments/logs/%x_%j.err

# eggNOG-mapper annotation of all 20 reference genome proteins.
# Downloads the eggNOG DB on first run (cached afterwards), then runs
# emapper.py with DIAMOND backend on the combined protein FASTA.

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
SIF="/global/scratch/users/junhohong2028/genomeocean_moe/eggnog_mapper.sif"
EGGNOG_DATA="/global/scratch/users/junhohong2028/genomeocean_moe/eggnog_data"
PROTEIN_DIR="$REPO_DIR/data/reference_genomes/protein"
OUT_DIR="$REPO_DIR/experiments/results/lr_match/eggnog"
TMPDIR_LOCAL="/global/scratch/users/junhohong2028/genomeocean_moe/.tmp/eggnog_$SLURM_JOB_ID"

mkdir -p "$EGGNOG_DATA" "$OUT_DIR" "$TMPDIR_LOCAL"

cd "$REPO_DIR"
echo "Job started: $(date)"
echo "Output: $OUT_DIR"

# 1. Download eggNOG DB manually (download_eggnog_data.py in 2.1.13 has stale
#    URLs pointing to eggnogdb.embl.de which 404; correct host is eggnog5.embl.de.
#    See https://github.com/eggnogdb/eggnog-mapper/issues/589.
EGGNOG_BASE="http://eggnog5.embl.de/download/emapperdb-5.0.2"
fetch_with_resume() {
    # wget --continue resumes if the local file exists and is shorter than
    # the server's; if it's already complete wget exits with "Nothing to do"
    # without re-downloading. We cd to the target dir because --continue
    # does not work reliably with -O.
    local url="$1" dir="$2"
    ( cd "$dir" && \
      wget --no-verbose --tries=5 --continue \
           --dns-timeout=30 --connect-timeout=60 "$url" )
}
if [ ! -f "$EGGNOG_DATA/eggnog.db" ]; then
    echo "=== Downloading eggNOG DB to $EGGNOG_DATA ==="
    fetch_with_resume "$EGGNOG_BASE/eggnog.db.gz"            "$EGGNOG_DATA"
    fetch_with_resume "$EGGNOG_BASE/eggnog_proteins.dmnd.gz" "$EGGNOG_DATA"
    fetch_with_resume "$EGGNOG_BASE/eggnog.taxa.tar.gz"      "$EGGNOG_DATA"
    echo "  Decompressing..."
    gunzip -f "$EGGNOG_DATA/eggnog.db.gz"
    gunzip -f "$EGGNOG_DATA/eggnog_proteins.dmnd.gz"
    tar -xzf "$EGGNOG_DATA/eggnog.taxa.tar.gz" -C "$EGGNOG_DATA"
    rm -f "$EGGNOG_DATA/eggnog.taxa.tar.gz"
else
    echo "=== eggNOG DB already cached ==="
fi

# 2. Concatenate all protein FASTAs, prefixing each header with the genome
#    short name so we can map results back to gene metadata.
COMBINED="$TMPDIR_LOCAL/all_proteins.faa"
echo "=== Building combined protein FASTA ==="
> "$COMBINED"
for faa in "$PROTEIN_DIR"/*.faa; do
    g=$(basename "$faa" .faa)
    awk -v g="$g" '/^>/{ split($1, a, " "); print ">" g "|" substr(a[1], 2); next } { print }' "$faa" >> "$COMBINED"
done
N=$(grep -c '^>' "$COMBINED")
echo "  Combined: $N proteins"

# 3. Run eggnog-mapper.
echo "=== Running emapper.py ==="
apptainer exec --bind /global/scratch/users/junhohong2028 "$SIF" \
    emapper.py \
        -i "$COMBINED" \
        -o moe_upcycled \
        --output_dir "$OUT_DIR" \
        --data_dir "$EGGNOG_DATA" \
        --temp_dir "$TMPDIR_LOCAL" \
        -m diamond \
        --cpu "$SLURM_CPUS_PER_TASK" \
        --tax_scope auto \
        --target_orthologs all \
        --go_evidence non-electronic \
        --override

echo "=== Done ==="
ls -lh "$OUT_DIR"
echo "Job finished: $(date)"

# Clean up temp
rm -rf "$TMPDIR_LOCAL"
