#!/usr/bin/env bash
# Run the P0-A pipeline end-to-end on LRC (or any Linux host with genomes present).
#
# Usage:
#   cd $REPO_DIR
#   source phase0/p0a/env.sh
#   bash phase0/p0a/run_p0a.sh                    # all steps
#   bash phase0/p0a/run_p0a.sh --steps extract,identity,splits
#   bash phase0/p0a/run_p0a.sh --dry-run
#
# Steps (in dependency order):
#   manifest   → genomes_manifest.tsv
#   extract    → cds_metadata.tsv + FASTAs
#   vectors    → cds_vectors.npz  (needs numpy)
#   identity   → identity_clusters_{90,70,50}.tsv  (needs mmseqs)
#   splits     → splits_*.tsv + updated metadata
#   test       → schema column guardrail

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=env.sh
source "${SCRIPT_DIR}/env.sh"

STEPS="manifest,extract,vectors,identity,splits,test"
DRY_RUN=0

while [ $# -gt 0 ]; do
    case "$1" in
        --steps) STEPS="$2"; shift 2 ;;
        --dry-run) DRY_RUN=1; shift ;;
        -h|--help)
            sed -n '2,20p' "$0"
            exit 0
            ;;
        *) echo "Unknown arg: $1" >&2; exit 1 ;;
    esac
done

run() {
    if [ "$DRY_RUN" -eq 1 ]; then
        echo "[dry-run] $*"
    else
        echo ">>> $*"
        "$@"
    fi
}

step_enabled() {
    echo ",${STEPS}," | grep -q ",${1},"
}

echo "========================================="
echo "Phase 0 P0-A pipeline"
echo "  REPO_DIR:  ${REPO_DIR}"
echo "  PYTHON:    ${PYTHON}"
echo "  PHASE:     ${PHASE0_PHASE}"
echo "  STEPS:     ${STEPS}"
echo "========================================="

if step_enabled manifest; then
    run "${PYTHON}" "${PHASE0}/p0a/00_build_genomes_manifest.py" \
        --fasta_dir "${PHASE0_GENOMES}/fasta" \
        --gff_dir   "${PHASE0_GENOMES}/gff3" \
        --output    "${PHASE0_DATA}/genomes_manifest.tsv"
fi

if step_enabled extract; then
    run "${PYTHON}" "${PHASE0}/p0a/01_extract_cds.py" \
        --manifest   "${PHASE0_DATA}/genomes_manifest.tsv" \
        --fasta_dir  "${PHASE0_GENOMES}/fasta" \
        --gff_dir    "${PHASE0_GENOMES}/gff3" \
        --output_dir "${PHASE0_CDS}" \
        --seed "${PHASE0_SEED}"
fi

if step_enabled vectors; then
    if ! "${PYTHON}" -c "import numpy" 2>/dev/null; then
        echo "WARNING: numpy not available — skipping vectors step." >&2
        echo "  Install: pip install numpy  OR  module load python/3.11" >&2
    else
        run "${PYTHON}" "${PHASE0}/p0a/01b_compute_cds_vectors.py" \
            --input_dir "${PHASE0_CDS}"
    fi
fi

if step_enabled identity; then
    if ! command -v mmseqs >/dev/null 2>&1; then
        echo "ERROR: mmseqs not in PATH. Install or symlink before running identity step." >&2
        exit 1
    fi
    run "${PYTHON}" "${PHASE0}/p0a/04_identity_clusters.py" \
        --metadata    "${PHASE0_CDS}/cds_metadata.tsv" \
        --protein_faa "${PHASE0_CDS}/protein_sequences.faa" \
        --output_dir  "${PHASE0_IDENTITY}" \
        --threads "${PHASE0_THREADS}" \
        --seed "${PHASE0_SEED}"
fi

if step_enabled splits; then
    _identity_arg=()
    if [ -d "${PHASE0_IDENTITY}" ] && \
       [ -f "${PHASE0_IDENTITY}/identity_clusters_90.tsv" ]; then
        _identity_arg=(--identity_dir "${PHASE0_IDENTITY}")
    fi
    run "${PYTHON}" "${PHASE0}/p0a/05_splits.py" \
        --metadata   "${PHASE0_CDS}/cds_metadata.tsv" \
        --output_dir "${PHASE0_SPLITS}" \
        --phase "${PHASE0_PHASE}" \
        --seed "${PHASE0_SEED}" \
        "${_identity_arg[@]}"
fi

if step_enabled test; then
    run "${PYTHON}" "${PHASE0}/tests/test_schema_columns.py"
fi

echo "========================================="
echo "P0-A pipeline finished: $(date -u +%FT%TZ)"
echo "  CDS metadata:  ${PHASE0_CDS}/cds_metadata.tsv"
echo "  Identity:      ${PHASE0_IDENTITY}/"
echo "  Splits:        ${PHASE0_SPLITS}/"
echo "========================================="
