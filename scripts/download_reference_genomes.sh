#!/bin/bash
# Download well-annotated reference genomes from NCBI RefSeq for expert
# specialization analysis (Phase B).
#
# Downloads FASTA (.fna) and GFF3 (.gff) for 5 model organisms.
# Output: data/reference_genomes/{fasta/, gff3/}
#
# Usage:
#   bash scripts/download_reference_genomes.sh

set -euo pipefail

REPO_DIR="/global/scratch/users/junhohong2028/genomeocean-moe"
OUT_DIR="$REPO_DIR/data/reference_genomes"
FASTA_DIR="$OUT_DIR/fasta"
GFF_DIR="$OUT_DIR/gff3"

mkdir -p "$FASTA_DIR" "$GFF_DIR"

# Reference genomes: accession, short name, organism
# All are NCBI RefSeq reference/representative genomes (PGAP annotation pipeline).
# Original 5 model organisms + 15 additional for routing fingerprint clustering.
declare -A GENOMES=(
    # --- Original 5 ---
    ["GCF_000005845"]="ecoli_k12"              # E. coli K-12 MG1655 (Gammaproteobacteria, 4.6 Mb)
    ["GCF_000009045"]="bsubtilis_168"          # B. subtilis 168 (Firmicutes, 4.2 Mb)
    ["GCF_000195955"]="mtb_h37rv"              # M. tuberculosis H37Rv (Actinobacteria, 4.4 Mb)
    ["GCF_000013425"]="saureus_nctc8325"       # S. aureus NCTC8325 (Firmicutes, 2.8 Mb)
    ["GCF_000006765"]="paeruginosa_pao1"       # P. aeruginosa PAO1 (Gammaproteobacteria, 6.3 Mb)
    # --- Proteobacteria ---
    ["GCF_000006745"]="vcholerae_n16961"       # V. cholerae O1 N16961 (Gammaproteobacteria, 4.0 Mb, 2 chr)
    ["GCF_000022005"]="ccrescentus_na1000"     # C. crescentus NA1000 (Alphaproteobacteria, 4.0 Mb)
    ["GCF_000008525"]="hpylori_26695"          # H. pylori 26695 (Epsilonproteobacteria, 1.7 Mb)
    # --- Firmicutes ---
    ["GCF_000009205"]="cdifficile_630"         # C. difficile 630 (Clostridia, 4.3 Mb)
    ["GCF_000006885"]="spneumoniae_tigr4"      # S. pneumoniae TIGR4 (Bacilli, 2.2 Mb)
    # --- Actinobacteria ---
    ["GCF_000203835"]="scoelicolor_a32"        # S. coelicolor A3(2) (Actinomycetia, 8.7 Mb, high GC)
    ["GCF_000196335"]="cglutamicum_13032"      # C. glutamicum ATCC 13032 (Actinomycetia, 3.3 Mb)
    # --- Bacteroidota ---
    ["GCF_000011065"]="bthetaiotaomicron_5482" # B. thetaiotaomicron VPI-5482 (Bacteroidia, 6.3 Mb)
    # --- Cyanobacteria ---
    ["GCF_000009725"]="synechocystis_6803"     # Synechocystis sp. PCC 6803 (Cyanobacteria, 3.6 Mb)
    # --- Deinococcota ---
    ["GCF_000008565"]="dradiodurans_r1"        # D. radiodurans R1 (Deinococci, 3.3 Mb, 2 chr)
    # --- Spirochaetota ---
    ["GCF_000008685"]="bburgdorferi_b31"       # B. burgdorferi B31 (Spirochaetia, 0.9 Mb + plasmids)
    # --- Archaea ---
    ["GCF_000091665"]="mjannaschii_dsm2661"    # M. jannaschii DSM 2661 (Euryarchaeota, 1.7 Mb)
    ["GCF_000006805"]="hsalinarum_nrc1"        # H. salinarum NRC-1 (Euryarchaeota, 2.6 Mb)
    # --- Additional ---
    ["GCF_000203855"]="lplantarum_wcfs1"       # L. plantarum WCFS1 (Lactobacillales, 3.3 Mb)
    ["GCF_000091545"]="tthermophilus_hb8"       # T. thermophilus HB8 (Deinococci, 2.1 Mb, thermophile)
)

NCBI_BASE="https://ftp.ncbi.nlm.nih.gov/genomes/all/GCF"

download_genome() {
    local accession="$1"
    local name="$2"

    # Extract path components: GCF_000005845 -> 000/005/845
    local digits="${accession#GCF_}"
    local d1="${digits:0:3}"
    local d2="${digits:3:3}"
    local d3="${digits:6:3}"

    echo "=== Downloading $name ($accession) ==="

    # Find the latest version directory
    local base_url="$NCBI_BASE/$d1/$d2/$d3"
    local version_dir
    version_dir=$(curl -s "$base_url/" | grep -oP "${accession}\.\d+_[^\"</ ]+" | sort -V | tail -1)

    if [ -z "$version_dir" ]; then
        echo "ERROR: Could not find version directory for $accession"
        echo "Trying direct datasets download..."
        # Fallback: use NCBI datasets CLI if available
        if command -v datasets &> /dev/null; then
            datasets download genome accession "$accession" --include genome,gff3 --filename "$OUT_DIR/${name}.zip"
            cd "$OUT_DIR" && unzip -o "${name}.zip" -d "${name}_tmp"
            find "${name}_tmp" -name "*.fna" -exec cp {} "$FASTA_DIR/${name}.fna" \;
            find "${name}_tmp" -name "*.gff" -exec cp {} "$GFF_DIR/${name}.gff" \;
            rm -rf "${name}_tmp" "${name}.zip"
            cd "$REPO_DIR"
        fi
        return
    fi

    local full_url="$base_url/$version_dir"

    # Download genomic FASTA
    local fasta_url="$full_url/${version_dir}_genomic.fna.gz"
    if [ ! -f "$FASTA_DIR/${name}.fna" ]; then
        echo "  Downloading FASTA: $fasta_url"
        curl -s -o "$FASTA_DIR/${name}.fna.gz" "$fasta_url"
        gunzip -f "$FASTA_DIR/${name}.fna.gz"
        echo "  Saved: $FASTA_DIR/${name}.fna"
    else
        echo "  FASTA already exists: $FASTA_DIR/${name}.fna"
    fi

    # Download GFF3
    local gff_url="$full_url/${version_dir}_genomic.gff.gz"
    if [ ! -f "$GFF_DIR/${name}.gff" ]; then
        echo "  Downloading GFF3: $gff_url"
        curl -s -o "$GFF_DIR/${name}.gff.gz" "$gff_url"
        gunzip -f "$GFF_DIR/${name}.gff.gz"
        echo "  Saved: $GFF_DIR/${name}.gff"
    else
        echo "  GFF3 already exists: $GFF_DIR/${name}.gff"
    fi
}

echo "Downloading reference genomes to $OUT_DIR"
echo "==========================================="

for accession in "${!GENOMES[@]}"; do
    download_genome "$accession" "${GENOMES[$accession]}"
done

echo ""
echo "==========================================="
echo "Download complete. Files:"
echo "  FASTA: $FASTA_DIR/"
ls -lh "$FASTA_DIR/" 2>/dev/null || echo "  (empty)"
echo "  GFF3:  $GFF_DIR/"
ls -lh "$GFF_DIR/" 2>/dev/null || echo "  (empty)"
echo ""
echo "Next step: python scripts/preprocess_annotations.py"
