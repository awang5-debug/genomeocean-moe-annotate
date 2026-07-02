#!/usr/bin/env bash
# Download the P0-A 20-genome FASTA + GFF3 bundle from NCBI RefSeq.
#
# Use this on LRC when Dori clusterfs is not mounted. ~115 MB total.
# Same accessions as phase0/data/genomes_manifest.tsv / Junho's set.
#
# Usage (from repo root on LRC):
#   bash phase0/p0a/fetch_genomes.sh
#
# Output:
#   phase0/genomes/fasta/*.fna
#   phase0/genomes/gff3/*.gff

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
FASTA_DIR="${REPO_DIR}/phase0/genomes/fasta"
GFF_DIR="${REPO_DIR}/phase0/genomes/gff3"

mkdir -p "${FASTA_DIR}" "${GFF_DIR}"

# accession -> short name (must match genomes_manifest genome_id stems)
declare -A GENOMES=(
    ["GCF_000005845"]="ecoli_k12"
    ["GCF_000009045"]="bsubtilis_168"
    ["GCF_000195955"]="mtb_h37rv"
    ["GCF_000013425"]="saureus_nctc8325"
    ["GCF_000006765"]="paeruginosa_pao1"
    ["GCF_000006745"]="vcholerae_n16961"
    ["GCF_000022005"]="ccrescentus_na1000"
    ["GCF_000008525"]="hpylori_26695"
    ["GCF_000009205"]="cdifficile_630"
    ["GCF_000006885"]="spneumoniae_tigr4"
    ["GCF_000203835"]="scoelicolor_a32"
    ["GCF_000196335"]="cglutamicum_13032"
    ["GCF_000011065"]="bthetaiotaomicron_5482"
    ["GCF_000009725"]="synechocystis_6803"
    ["GCF_000008565"]="dradiodurans_r1"
    ["GCF_000008685"]="bburgdorferi_b31"
    ["GCF_000091665"]="mjannaschii_dsm2661"
    ["GCF_000006805"]="hsalinarum_nrc1"
    ["GCF_000203855"]="lplantarum_wcfs1"
    ["GCF_000091545"]="tthermophilus_hb8"
)

NCBI_BASE="https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF"

download_genome() {
    local accession="$1"
    local name="$2"
    local digits="${accession#GCF_}"
    local d1="${digits:0:3}" d2="${digits:3:3}" d3="${digits:6:3}"
    local base_url="${NCBI_BASE}/${d1}/${d2}/${d3}"

    echo "=== ${name} (${accession}) ==="

    if [ -f "${FASTA_DIR}/${name}.fna" ] && [ -f "${GFF_DIR}/${name}.gff" ]; then
        echo "  already present — skipping"
        return 0
    fi

    local version_dir
    version_dir=$(curl -fsSL "${base_url}/" \
        | grep -oP "${accession}\.\d+_[^\"</ ]+" | sort -V | tail -1)

    if [ -z "${version_dir}" ]; then
        echo "ERROR: no version dir for ${accession}" >&2
        return 1
    fi

    local full_url="${base_url}/${version_dir}"

    if [ ! -f "${FASTA_DIR}/${name}.fna" ]; then
        echo "  FASTA ..."
        curl -fsSL "${full_url}/${version_dir}_genomic.fna.gz" \
            | gunzip > "${FASTA_DIR}/${name}.fna"
    fi

    if [ ! -f "${GFF_DIR}/${name}.gff" ]; then
        echo "  GFF3 ..."
        curl -fsSL "${full_url}/${version_dir}_genomic.gff.gz" \
            | gunzip > "${GFF_DIR}/${name}.gff"
    fi
}

echo "Downloading 20 P0-A genomes → ${REPO_DIR}/phase0/genomes/"
echo "==========================================="

for accession in "${!GENOMES[@]}"; do
    download_genome "${accession}" "${GENOMES[$accession]}"
done

N_FNA=$(find "${FASTA_DIR}" -name '*.fna' | wc -l)
N_GFF=$(find "${GFF_DIR}" -name '*.gff' | wc -l)

echo ""
echo "==========================================="
echo "Done: ${N_FNA} FASTA, ${N_GFF} GFF"
if [ "${N_FNA}" -ne 20 ] || [ "${N_GFF}" -ne 20 ]; then
    echo "WARNING: expected 20 of each" >&2
    exit 1
fi
echo "Next: sbatch submit/p0a/run_pipeline.sh"
echo "==========================================="
