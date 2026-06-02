#!/bin/bash
# Download protein FASTA for the 20 reference genomes used in routing
# fingerprint analysis. Uses the same NCBI accessions as
# scripts/download_reference_genomes.sh; output saved to data/reference_genomes/protein/.
#
# Usage:
#   bash scripts/download_proteins.sh

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
OUT_DIR="$REPO_DIR/data/reference_genomes/protein"
mkdir -p "$OUT_DIR"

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

for accession in "${!GENOMES[@]}"; do
    name="${GENOMES[$accession]}"
    out="$OUT_DIR/${name}.faa"
    if [ -s "$out" ]; then
        echo "  [skip] $name already downloaded"
        continue
    fi

    digits="${accession#GCF_}"
    base_url="$NCBI_BASE/${digits:0:3}/${digits:3:3}/${digits:6:3}"
    version_dir=$(curl -s "$base_url/" \
        | grep -oP "${accession}\.\d+_[^\"</ ]+" | sort -V | tail -1)

    if [ -z "$version_dir" ]; then
        echo "  [error] cannot resolve $accession" >&2
        continue
    fi

    url="$base_url/$version_dir/${version_dir}_protein.faa.gz"
    echo "  $name <- $url"
    curl -s -o "${out}.gz" "$url"
    gunzip -f "${out}.gz"
    echo "    $(grep -c '^>' "$out") proteins"
done

echo
echo "Total proteins: $(grep -h -c '^>' "$OUT_DIR"/*.faa | paste -sd+ | bc)"
echo "Saved to: $OUT_DIR"
