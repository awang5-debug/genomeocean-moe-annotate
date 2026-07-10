#!/usr/bin/env bash
# One-shot full LRC archive: gold bundle (F1–F9 + eval + optional shards).
#
# Run on LRC login node:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash submit/p0a/backup_lrc_full_now.sh
#
# Output:
#   phase0/archive/p0a_gold_YYYYMMDD_HHMMSS.tar.gz  (with routing shards)
#   phase0/archive/LRC_ARCHIVE_INDEX.txt            (paths + sizes)

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

echo "Repo: ${REPO_DIR}"
echo "Time: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo ""

bash "${REPO_DIR}/submit/p0a/backup_p0a_bundle.sh" --with-shards

ARCHIVE_DIR="${PHASE0_ARCHIVE_DIR:-${REPO_DIR}/phase0/archive}"
INDEX="${ARCHIVE_DIR}/LRC_ARCHIVE_INDEX.txt"

{
    echo "LRC archive index"
    echo "updated_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "repo_dir: ${REPO_DIR}"
    echo ""
    echo "=== tarballs (newest first) ==="
    ls -lht "${ARCHIVE_DIR}"/p0a_gold_*.tar.gz 2>/dev/null | head -5 || true
    echo ""
    echo "=== live F9 + eval artifacts (also inside latest gold tar if backup succeeded) ==="
    ls -lh "${REPO_DIR}"/phase0/features/F9*.npy 2>/dev/null || true
    ls -lh "${REPO_DIR}"/phase0/retrieval/f9*.tsv 2>/dev/null || true
    ls -lh "${REPO_DIR}"/phase0/retrieval/hybrid_sweeps_metrics.tsv 2>/dev/null || true
    ls -lh "${REPO_DIR}"/phase0/reports/f9*.md "${REPO_DIR}"/phase0/reports/f1f7*.md 2>/dev/null || true
    echo ""
    echo "=== restore ==="
    echo "  tar -xzf phase0/archive/p0a_gold_<stamp>.tar.gz -C /path/to/genomeocean-moe-j"
} | tee "${INDEX}"

echo ""
echo "Done. Index: ${INDEX}"
