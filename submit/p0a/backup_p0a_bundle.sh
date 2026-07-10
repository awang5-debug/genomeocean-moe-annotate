#!/bin/bash
# Archive the P0-A gold bundle on LRC scratch (not GitHub).
#
# Keeps the expensive / hard-to-regenerate artifacts in one tarball:
#   metadata, protein FASTA, composition vectors, F1/F2, labels,
#   identity clusters, atlas members, and key eval results.
#
# Usage:
#   cd $REPO_DIR
#   bash submit/p0a/backup_p0a_bundle.sh
#   bash submit/p0a/backup_p0a_bundle.sh --with-shards   # include GPU routing shards
#
# Output default:
#   ${REPO_DIR}/phase0/archive/p0a_gold_YYYYMMDD_HHMMSS.tar.gz
#
# Override destination:
#   export PHASE0_ARCHIVE_DIR=/global/scratch/users/awang5/p0a_archives
#   bash submit/p0a/backup_p0a_bundle.sh

set -euo pipefail

WITH_SHARDS=0
if [ "${1:-}" = "--with-shards" ]; then
    WITH_SHARDS=1
fi

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

ARCHIVE_DIR="${PHASE0_ARCHIVE_DIR:-${REPO_DIR}/phase0/archive}"
STAMP="$(date +%Y%m%d_%H%M%S)"
BUNDLE_NAME="p0a_gold_${STAMP}"
STAGING="${ARCHIVE_DIR}/.staging_${BUNDLE_NAME}"
OUT_TAR="${ARCHIVE_DIR}/${BUNDLE_NAME}.tar.gz"
MANIFEST="${STAGING}/MANIFEST.txt"

mkdir -p "${ARCHIVE_DIR}" "${STAGING}"

# --- required paths (fail if missing) ---
REQUIRED=(
    phase0/cds/cds_metadata.tsv
    phase0/cds/cds_vectors.npz
    phase0/cds/protein_sequences.faa
    phase0/features/F1.npy
    phase0/features/F2.npy
)

MISSING=0
for f in "${REQUIRED[@]}"; do
    if [ ! -f "${REPO_DIR}/${f}" ]; then
        echo "ERROR: required file missing: ${f}" >&2
        MISSING=1
    fi
done
if [ "${MISSING}" -ne 0 ]; then
    rm -rf "${STAGING}"
    exit 1
fi

copy_if_exists() {
    local rel="$1"
    if [ -e "${REPO_DIR}/${rel}" ]; then
        mkdir -p "${STAGING}/$(dirname "${rel}")"
        cp -a "${REPO_DIR}/${rel}" "${STAGING}/${rel}"
    fi
}

# --- core data ---
for f in \
    phase0/cds/cds_metadata.tsv \
    phase0/cds/cds_metadata.provenance.json \
    phase0/cds/cds_vectors.npz \
    phase0/cds/protein_sequences.faa \
    phase0/features/F1.npy \
    phase0/features/F2.npy \
    phase0/features/F3.npy \
    phase0/features/F4.npy \
    phase0/features/F5.npy \
    phase0/features/F7.npy \
    phase0/features/F9.npy \
    phase0/features/F9_300.npy \
    phase0/features/F9_600.npy \
    phase0/features/F9_900.npy \
    phase0/features/feature_manifest.json \
    phase0/features/f1_alignment.tsv
do
    copy_if_exists "${f}"
done

# Merged routing NPZ (all genomes concatenated — avoids re-merge if shards lost)
if [ -d "${REPO_DIR}/phase0/features/routing_merged" ]; then
    mkdir -p "${STAGING}/phase0/features/routing_merged"
    cp -a "${REPO_DIR}/phase0/features/routing_merged/." "${STAGING}/phase0/features/routing_merged/"
fi

# --- labels ---
if [ -d "${REPO_DIR}/phase0/labels" ]; then
    mkdir -p "${STAGING}/phase0/labels"
    cp -a "${REPO_DIR}/phase0/labels/." "${STAGING}/phase0/labels/"
fi

# --- identity clusters ---
if [ -d "${REPO_DIR}/phase0/identity" ]; then
    mkdir -p "${STAGING}/phase0/identity"
    cp -a "${REPO_DIR}/phase0/identity/." "${STAGING}/phase0/identity/"
fi

# --- atlas ---
for f in \
    phase0/atlas/atlas_A1_members.tsv \
    phase0/atlas/atlas_A1_random_members.tsv \
    phase0/atlas/atlas_A1_leave_genus_members.tsv \
    phase0/atlas/atlas_manifest.tsv
do
    copy_if_exists "${f}"
done

# --- annotations (optional) ---
if [ -d "${REPO_DIR}/phase0/annotations" ]; then
    mkdir -p "${STAGING}/phase0/annotations"
    cp -a "${REPO_DIR}/phase0/annotations/." "${STAGING}/phase0/annotations/"
fi

# --- eval results (optional but recommended) ---
for f in \
    phase0/reports/presentation_summary.md \
    phase0/reports/retrieval_report.md \
    phase0/retrieval/retrieval_metrics_sweep.tsv \
    phase0/retrieval/retrieval_metrics.tsv \
    phase0/retrieval/broad_per_category.tsv \
    phase0/retrieval/hybrid_metrics.tsv \
    phase0/retrieval/hybrid_metrics_all.tsv \
    phase0/retrieval/head_to_head_metrics.tsv \
    phase0/retrieval/broad_per_category_hybrid.tsv \
    phase0/retrieval/retrieval_topk_F2.tsv \
    phase0/retrieval/retrieval_topk_hybrid.tsv \
    phase0/reports/overnight_summary.md \
    phase0/reports/validation_report.md \
    phase0/retrieval/moe_native_metrics.tsv \
    phase0/reports/moe_native_summary.md \
    phase0/reports/moe_hard_identity_summary.md \
    phase0/features/feature_verify_report.md \
    phase0/retrieval/moe_hard_identity_metrics.tsv \
    phase0/retrieval/retrieval_topk_moe_F7.tsv \
    phase0/retrieval/retrieval_topk_moe_F2.tsv \
    phase0/retrieval/f9_native_metrics.tsv \
    phase0/retrieval/f9_native_per_query.tsv \
    phase0/retrieval/f9_hard_identity_metrics.tsv \
    phase0/retrieval/f9_hard_identity_per_query.tsv \
    phase0/retrieval/hybrid_sweeps_metrics.tsv \
    phase0/reports/f9_hard_reviewer_diagnostics.md \
    phase0/reports/f9_experiment_report.md \
    phase0/reports/f9_reviewer_diagnostics.md \
    phase0/reports/f1f7_rigorous_summary.md \
    phase0/reports/f1f7_reviewer_diagnostics.md
do
    copy_if_exists "${f}"
done

if [ "${WITH_SHARDS}" -eq 1 ] && [ -d "${REPO_DIR}/phase0/features/routing_shards" ]; then
    echo "Including routing shards (large)..."
    mkdir -p "${STAGING}/phase0/features"
    cp -a "${REPO_DIR}/phase0/features/routing_shards" "${STAGING}/phase0/features/"
fi

# --- manifest ---
{
    echo "P0-A gold bundle"
    echo "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "repo_dir: ${REPO_DIR}"
    if command -v git >/dev/null 2>&1 && git -C "${REPO_DIR}" rev-parse HEAD >/dev/null 2>&1; then
        echo "git_commit: $(git -C "${REPO_DIR}" rev-parse HEAD)"
        echo "git_branch: $(git -C "${REPO_DIR}" rev-parse --abbrev-ref HEAD)"
    fi
    echo ""
    echo "contents:"
    (cd "${STAGING}" && find . -type f | sort | while read -r p; do
        sz=$(stat -c%s "${STAGING}/${p}" 2>/dev/null || stat -f%z "${STAGING}/${p}")
        printf "  %s\t%s bytes\n" "${p}" "${sz}"
    done)
} > "${MANIFEST}"

echo ">>> creating ${OUT_TAR}"
tar -czf "${OUT_TAR}" -C "${STAGING}" .
rm -rf "${STAGING}"

ls -lh "${OUT_TAR}"
echo ""
echo "Done. Gold bundle:"
echo "  ${OUT_TAR}"
echo ""
echo "Restore into a fresh repo clone:"
echo "  tar -xzf ${OUT_TAR} -C /path/to/genomeocean-moe-j"
