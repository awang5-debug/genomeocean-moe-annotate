#!/usr/bin/env bash
# Copy the P0-A 20-genome FASTA + GFF3 bundle onto LRC scratch.
#
# These files are gitignored (~115 MB) and live on Dori at:
#   /clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/phase0/genomes/
#
# Run FROM an LRC login node (e.g. lrc-login) after cloning the repo:
#
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash phase0/p0a/sync_genomes_from_dori.sh
#
# Override source if needed:
#   GENOME_SOURCE=/other/path/phase0/genomes bash phase0/p0a/sync_genomes_from_dori.sh
#
# If clusterfs is not mounted on LRC, rsync over SSH from Dori instead:
#   rsync -avP awang5@jgi-interactive05.jgi.lbl.gov:/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/phase0/genomes/ \
#         /global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/
#
# Or push FROM Dori (ln005) TO LRC scratch:
#   rsync -avP phase0/genomes/ awang5@lrc-login.lbl.gov:/global/scratch/users/awang5/genomeocean-moe-j/phase0/genomes/

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
DEST="${REPO_DIR}/phase0/genomes"

# Default: Dori home (works if /clusterfs is NFS-mounted on LRC)
GENOME_SOURCE="${GENOME_SOURCE:-/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j/phase0/genomes}"

echo "========================================="
echo "Sync P0-A genomes"
echo "  Source: ${GENOME_SOURCE}"
echo "  Dest:   ${DEST}"
echo "========================================="

if [ ! -d "${GENOME_SOURCE}/fasta" ] || [ ! -d "${GENOME_SOURCE}/gff3" ]; then
    echo "ERROR: source not found or incomplete." >&2
    echo "" >&2
    echo "Expected:" >&2
    echo "  ${GENOME_SOURCE}/fasta/*.fna  (20 files)" >&2
    echo "  ${GENOME_SOURCE}/gff3/*.gff   (20 files)" >&2
    echo "" >&2
    echo "If /clusterfs is not visible on LRC, copy from Dori over SSH:" >&2
    echo "  rsync -avP awang5@dori.jgi.doe.gov:${GENOME_SOURCE}/ ${DEST}/" >&2
    exit 1
fi

mkdir -p "${DEST}/fasta" "${DEST}/gff3"

echo ">>> rsync fasta/"
rsync -a --info=progress2 "${GENOME_SOURCE}/fasta/" "${DEST}/fasta/"

echo ">>> rsync gff3/"
rsync -a --info=progress2 "${GENOME_SOURCE}/gff3/" "${DEST}/gff3/"

N_FNA=$(find "${DEST}/fasta" -name '*.fna' | wc -l)
N_GFF=$(find "${DEST}/gff3" -name '*.gff' | wc -l)

echo "========================================="
echo "Done."
echo "  FASTA files: ${N_FNA}"
echo "  GFF files:   ${N_GFF}"
if [ "${N_FNA}" -ne 20 ] || [ "${N_GFF}" -ne 20 ]; then
    echo "WARNING: expected 20 of each; check source." >&2
    exit 1
fi
echo "Ready to run: sbatch submit/p0a/run_pipeline.sh"
echo "========================================="
