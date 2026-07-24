#!/usr/bin/env bash
# Package LeAnn handover data from LRC (sequences, labels, MoE features, metrics).
#
# Run on LRC login node (not Dori — most gold data lives only on LRC):
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash submit/p0a/package_leann_handover.sh
#
# Outputs under:
#   phase0/archive/leann_handover_<stamp>/
#     INVENTORY.txt          what was found / missing
#     CHECKSUMS.sha256       sha256 of every packaged file
#     INDEX.md               human index for Google Drive
#     01_test_data.tar.gz    CDS sequences + metadata + labels + splits + identity
#     02_moe_features.tar.gz F1–F9 (+ BC views if present); optional shards
#     03_results_metrics.tar.gz metrics / hit@k / summaries (excludes huge top-k dumps)
#     04_phase2_product.tar.gz Phase2 CDS/DIAMOND/gap/seal artifacts
#     05_hmmer.tar.gz        HMMER domtbl + labels_phase2 (if present)
#     github_safe/           small files safe to commit / rsync to Dori → GitHub
#
# Optional:
#   INCLUDE_SHARDS=1 bash submit/p0a/package_leann_handover.sh
#   INCLUDE_TOPK=1   bash submit/p0a/package_leann_handover.sh
#   INCLUDE_GENOMES=1 bash submit/p0a/package_leann_handover.sh
#
# After packaging:
#   1) Upload the *.tar.gz + INDEX.md + CHECKSUMS.sha256 to shared Google Drive
#   2) On Dori: rsync github_safe/ into the repo and commit (see HANDOVER.md)

set -euo pipefail

INCLUDE_SHARDS="${INCLUDE_SHARDS:-0}"
INCLUDE_TOPK="${INCLUDE_TOPK:-0}"
INCLUDE_GENOMES="${INCLUDE_GENOMES:-0}"

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"

STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_ROOT="${PHASE0_HANDOVER_DIR:-${REPO_DIR}/phase0/archive/leann_handover_${STAMP}}"
STAGING="${OUT_ROOT}/.staging"
SAFE="${OUT_ROOT}/github_safe"
INV="${OUT_ROOT}/INVENTORY.txt"
INDEX="${OUT_ROOT}/INDEX.md"
SUMS="${OUT_ROOT}/CHECKSUMS.sha256"

mkdir -p "${STAGING}"/{01_test_data,02_moe_features,03_results_metrics,04_phase2_product,05_hmmer} \
         "${SAFE}/team_reviews/artifacts" "${SAFE}/phase0/reports" "${SAFE}/phase0/retrieval"

GIT_SHA="unknown"
GIT_BRANCH="unknown"
if command -v git >/dev/null 2>&1 && git -C "${REPO_DIR}" rev-parse HEAD >/dev/null 2>&1; then
  GIT_SHA="$(git -C "${REPO_DIR}" rev-parse HEAD)"
  GIT_BRANCH="$(git -C "${REPO_DIR}" rev-parse --abbrev-ref HEAD)"
fi

copy_path() {
  local rel="$1"
  local bucket="$2"
  local src="${REPO_DIR}/${rel}"
  if [ -e "${src}" ]; then
    mkdir -p "${STAGING}/${bucket}/$(dirname "${rel}")"
    cp -a "${src}" "${STAGING}/${bucket}/${rel}"
    echo "OK   ${rel}" >> "${INV}"
    return 0
  fi
  echo "MISS ${rel}" >> "${INV}"
  return 1
}

copy_tree_if() {
  local rel="$1"
  local bucket="$2"
  local src="${REPO_DIR}/${rel}"
  if [ -d "${src}" ]; then
    mkdir -p "${STAGING}/${bucket}/$(dirname "${rel}")"
    cp -a "${src}" "${STAGING}/${bucket}/${rel}"
    echo "OK   ${rel}/" >> "${INV}"
    return 0
  fi
  echo "MISS ${rel}/" >> "${INV}"
  return 1
}

copy_safe_file() {
  local rel="$1"
  local src="${REPO_DIR}/${rel}"
  if [ -f "${src}" ]; then
    local sz
    sz=$(stat -c%s "${src}" 2>/dev/null || echo 0)
    if [ "${sz}" -le $((5 * 1024 * 1024)) ]; then
      mkdir -p "${SAFE}/$(dirname "${rel}")"
      cp -a "${src}" "${SAFE}/${rel}"
    fi
  fi
}

{
  echo "LeAnn handover package inventory"
  echo "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "repo_dir: ${REPO_DIR}"
  echo "git_commit: ${GIT_SHA}"
  echo "git_branch: ${GIT_BRANCH}"
  echo "include_shards: ${INCLUDE_SHARDS}"
  echo "include_topk: ${INCLUDE_TOPK}"
  echo "include_genomes: ${INCLUDE_GENOMES}"
  echo ""
  echo "=== copy log ==="
} > "${INV}"

echo ">>> Packaging into ${OUT_ROOT}"

echo ">>> 01_test_data"
for f in \
  phase0/cds/cds_metadata.tsv \
  phase0/cds/cds_metadata.provenance.json \
  phase0/cds/protein_sequences.faa \
  phase0/cds/cds_sequences.fna \
  phase0/cds/cds_vectors.npz \
  phase0/cds_phase2/cds_metadata.tsv \
  phase0/cds_phase2/cds_metadata.provenance.json \
  phase0/cds_phase2/protein_sequences.faa \
  phase0/cds_phase2/cds_sequences.fna \
  phase0/cds_phase2/cds_vectors.npz \
  phase0/data/genomes_manifest.tsv \
  phase0/data/phase2_panel_manifest.tsv \
  phase0/data/phase2_candidate_genomes.tsv
do
  copy_path "${f}" 01_test_data || true
done
copy_tree_if phase0/labels 01_test_data || true
copy_tree_if phase0/labels_phase2 01_test_data || true
copy_tree_if phase0/splits 01_test_data || true
copy_tree_if phase0/splits_phase2 01_test_data || true
copy_tree_if phase0/identity 01_test_data || true
copy_tree_if phase0/identity_phase2 01_test_data || true
if [ "${INCLUDE_GENOMES}" = "1" ]; then
  copy_tree_if phase0/genomes 01_test_data || true
fi

echo ">>> 02_moe_features"
for f in \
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
  phase0/features/f1_alignment.tsv \
  phase0/features/feature_verify_report.md \
  phase0/features/baseline_views.json
do
  copy_path "${f}" 02_moe_features || true
done
# BC baselines
if [ -d "${REPO_DIR}/phase0/features" ]; then
  mkdir -p "${STAGING}/02_moe_features/phase0/features"
  shopt -s nullglob
  for f in "${REPO_DIR}"/phase0/features/BC*.npz; do
    cp -a "${f}" "${STAGING}/02_moe_features/phase0/features/"
    echo "OK   phase0/features/$(basename "${f}")" >> "${INV}"
  done
  shopt -u nullglob
fi
copy_tree_if phase0/features_phase2 02_moe_features || true
copy_tree_if phase0/features/routing_merged 02_moe_features || true
if [ "${INCLUDE_SHARDS}" = "1" ]; then
  copy_tree_if phase0/features/routing_shards 02_moe_features || true
fi

echo ">>> 03_results_metrics"
copy_tree_if phase0/retrieval 03_results_metrics || true
# Drop huge top-k by default after copy (saves Drive space)
if [ "${INCLUDE_TOPK}" != "1" ] && [ -d "${STAGING}/03_results_metrics/phase0/retrieval" ]; then
  find "${STAGING}/03_results_metrics/phase0/retrieval" -type f \
    \( -name 'retrieval_topk*.tsv' -o -name '*per_query*.tsv' -o -name 'retrieval_extra_*.tsv' \) \
    -delete 2>/dev/null || true
  echo "NOTE dropped large top-k / per-query TSVs (set INCLUDE_TOPK=1 to keep)" >> "${INV}"
fi
copy_tree_if phase0/reports 03_results_metrics || true
copy_tree_if team_reviews/artifacts 03_results_metrics || true
copy_path seal.md 03_results_metrics || true
copy_path HANDOVER.md 03_results_metrics || true

echo ">>> 04_phase2_product"
copy_tree_if phase0/diamond 04_phase2_product || true
copy_tree_if phase0/diamond_phase2 04_phase2_product || true
copy_tree_if phase0/retrieval_phase2 04_phase2_product || true
copy_tree_if phase0/calibration 04_phase2_product || true
copy_tree_if phase0/atlas 04_phase2_product || true

echo ">>> 05_hmmer"
# labels_phase2 also in 01; keep HMMER heavy outputs here
if [ -d "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume" ]; then
  mkdir -p "${STAGING}/05_hmmer/phase0/.scratch/hmmer_phase2_resume"
  for f in pfam.partial.domtblout pfam.remaining.domtblout pfam.merged.domtblout \
           done_ids.txt run_resume.sh submit.sbatch; do
    if [ -e "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume/${f}" ]; then
      cp -a "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume/${f}" \
        "${STAGING}/05_hmmer/phase0/.scratch/hmmer_phase2_resume/"
      echo "OK   phase0/.scratch/hmmer_phase2_resume/${f}" >> "${INV}"
    else
      echo "MISS phase0/.scratch/hmmer_phase2_resume/${f}" >> "${INV}"
    fi
  done
fi
if [ -f "${REPO_DIR}/phase0/.scratch/hmmer_phase2/pfam.domtblout" ]; then
  mkdir -p "${STAGING}/05_hmmer/phase0/.scratch/hmmer_phase2"
  cp -a "${REPO_DIR}/phase0/.scratch/hmmer_phase2/pfam.domtblout" \
    "${STAGING}/05_hmmer/phase0/.scratch/hmmer_phase2/"
  echo "OK   phase0/.scratch/hmmer_phase2/pfam.domtblout" >> "${INV}"
fi
copy_tree_if phase0/labels_phase2 05_hmmer || true
if [ -f "${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm" ]; then
  # Pfam is large; record path only unless INCLUDE_GENOMES (reuse flag as "include bulky refs")
  if [ "${INCLUDE_GENOMES}" = "1" ]; then
    copy_path phase0/data/pfam/Pfam-A.hmm 05_hmmer || true
  else
    echo "NOTE skip Pfam-A.hmm (set INCLUDE_GENOMES=1 to include); path=phase0/data/pfam/Pfam-A.hmm" >> "${INV}"
  fi
fi

echo ">>> github_safe mirror (<=5 MiB each)"
for f in \
  phase0/retrieval/moe_native_metrics.tsv \
  phase0/retrieval/moe_hard_identity_metrics.tsv \
  phase0/retrieval/f9_native_metrics.tsv \
  phase0/retrieval/f9_hard_identity_metrics.tsv \
  phase0/retrieval/hybrid_sweeps_metrics.tsv \
  phase0/retrieval/retrieval_metrics.tsv \
  phase0/retrieval/retrieval_metrics_sweep.tsv \
  phase0/retrieval/head_to_head_metrics.tsv \
  phase0/retrieval/broad_per_category.tsv \
  phase0/retrieval/broad_per_category_hybrid.tsv \
  phase0/reports/moe_native_summary.md \
  phase0/reports/moe_hard_identity_summary.md \
  phase0/reports/geometry_retrieval_summary.json \
  phase0/reports/geometry_retrieval_summary.md \
  phase0/reports/metrics_test.json \
  phase0/reports/metrics_calibration.json \
  phase0/reports/f9_experiment_report.md \
  phase0/reports/f1f7_rigorous_summary.md \
  phase0/features/feature_manifest.json \
  seal.md \
  HANDOVER.md
do
  copy_safe_file "${f}"
done
if [ -d "${REPO_DIR}/team_reviews/artifacts" ]; then
  mkdir -p "${SAFE}/team_reviews/artifacts"
  shopt -s nullglob
  for f in "${REPO_DIR}"/team_reviews/artifacts/*; do
    [ -f "${f}" ] || continue
    sz=$(stat -c%s "${f}")
    if [ "${sz}" -le $((5 * 1024 * 1024)) ]; then
      cp -a "${f}" "${SAFE}/team_reviews/artifacts/"
    fi
  done
  shopt -u nullglob
fi
shopt -s nullglob
for f in \
  "${REPO_DIR}"/phase0/reports/*summary* \
  "${REPO_DIR}"/phase0/reports/f9* \
  "${REPO_DIR}"/phase0/reports/f1f7* \
  "${REPO_DIR}"/phase0/reports/phase2* \
  "${REPO_DIR}"/phase0/reports/validation*
do
  [ -f "${f}" ] || continue
  rel="${f#${REPO_DIR}/}"
  copy_safe_file "${rel}"
done
shopt -u nullglob

echo ">>> creating tarballs"
tar_one() {
  local name="$1"
  local dir="${STAGING}/${name}"
  local out="${OUT_ROOT}/${name}.tar.gz"
  if [ -z "$(find "${dir}" -type f 2>/dev/null | head -1)" ]; then
    echo "SKIP empty ${name}" | tee -a "${INV}"
    return 0
  fi
  tar -czf "${out}" -C "${dir}" .
  ls -lh "${out}"
  echo "TAR  ${name}.tar.gz" >> "${INV}"
}

tar_one 01_test_data
tar_one 02_moe_features
tar_one 03_results_metrics
tar_one 04_phase2_product
tar_one 05_hmmer

(
  cd "${OUT_ROOT}"
  sha256sum INVENTORY.txt ./*.tar.gz 2>/dev/null || true
  if [ -d github_safe ]; then
    find github_safe -type f | sort | xargs -r sha256sum
  fi
) > "${SUMS}"

MISS_COUNT="$(grep -c '^MISS ' "${INV}" || true)"
OK_COUNT="$(grep -c '^OK   ' "${INV}" || true)"

{
  echo "# LeAnn handover package"
  echo ""
  echo "- **created_utc:** $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "- **git:** \`${GIT_BRANCH}\` @ \`${GIT_SHA}\`"
  echo "- **source:** \`${REPO_DIR}\`"
  echo "- **files copied OK:** ${OK_COUNT}"
  echo "- **paths missing:** ${MISS_COUNT} (see INVENTORY.txt)"
  echo ""
  echo "## Upload to Google Drive"
  echo ""
  echo "Upload this entire folder (all \`*.tar.gz\` + \`INDEX.md\` + \`INVENTORY.txt\` + \`CHECKSUMS.sha256\`)."
  echo ""
  echo "| Archive | Contents |"
  echo "|---------|----------|"
  echo "| \`01_test_data.tar.gz\` | CDS/protein FASTA, metadata, labels, splits, identity |"
  echo "| \`02_moe_features.tar.gz\` | MoE F1–F9 (+ BC* baselines); shards if INCLUDE_SHARDS=1 |"
  echo "| \`03_results_metrics.tar.gz\` | metrics / hit@k tables, summaries, artifacts |"
  echo "| \`04_phase2_product.tar.gz\` | Phase2 DIAMOND / gap / retrieval_phase2 / calibration |"
  echo "| \`05_hmmer.tar.gz\` | HMMER domtbl + Phase2 family labels |"
  echo ""
  echo "## Restore"
  echo ""
  echo '```bash'
  echo "cd /path/to/genomeocean-moe-j"
  echo "tar -xzf 01_test_data.tar.gz"
  echo "tar -xzf 02_moe_features.tar.gz"
  echo "tar -xzf 03_results_metrics.tar.gz"
  echo "tar -xzf 04_phase2_product.tar.gz"
  echo "tar -xzf 05_hmmer.tar.gz"
  echo '```'
  echo ""
  echo "## GitHub (small only)"
  echo ""
  echo "Copy \`github_safe/\` into the repo on Dori and commit. Do **not** commit \`*.npy\` / \`*.faa\` / huge top-k TSVs."
  echo ""
  echo "## Critical missing paths"
  echo ""
  echo '```'
  grep '^MISS ' "${INV}" | head -80 || echo "(none)"
  echo '```'
  echo ""
  echo "## Tarball sizes"
  echo ""
  echo '```'
  ls -lh "${OUT_ROOT}"/*.tar.gz 2>/dev/null || echo "(none)"
  echo '```'
} > "${INDEX}"

{
  echo ""
  echo "=== critical presence ==="
  for f in \
    phase0/cds/cds_metadata.tsv \
    phase0/cds/protein_sequences.faa \
    phase0/features/F1.npy \
    phase0/features/F7.npy \
    phase0/features/F9.npy \
    phase0/features/feature_manifest.json \
    phase0/cds_phase2/cds_metadata.tsv \
    phase0/labels_phase2/family_labels_hmmer.tsv \
    phase0/retrieval/moe_native_metrics.tsv
  do
    if [ -e "${REPO_DIR}/${f}" ]; then
      ls -lh "${REPO_DIR}/${f}"
    else
      echo "MISSING_CRITICAL ${f}"
    fi
  done
} | tee -a "${INV}"

rm -rf "${STAGING}"

echo ""
echo "DONE: ${OUT_ROOT}"
echo "Read: ${INDEX}"
echo "Missing count: ${MISS_COUNT}"
echo ""
echo "Next:"
echo "  1) Upload ${OUT_ROOT} to shared Google Drive"
echo "  2) rsync github_safe to Dori and git commit"
