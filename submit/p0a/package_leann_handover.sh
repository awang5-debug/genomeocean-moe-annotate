#!/usr/bin/env bash
# Package LeAnn handover data from LRC (sequences, labels, MoE features, metrics).
#
# Docs:
#   HANDOVER.md
#   team_reviews/handover/PROJECT_FULL_REPORT.md
#   team_reviews/handover/DATA_STATUS.md
#
# Run on LRC login node:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   DRY_RUN=1 bash submit/p0a/package_leann_handover.sh    # sizes only
#   bash submit/p0a/package_leann_handover.sh               # default pack
#   INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 \
#     bash submit/p0a/package_leann_handover.sh             # full laptop/Drive pack
#
# Output folder (clear name):
#   phase0/archive/leann_handover_<stamp>/
#     README_START_HERE.md
#     INVENTORY.txt
#     CHECKSUMS.sha256
#     00_docs_talks_figures.tar.gz
#     01_cds_sequences_labels_splits.tar.gz
#     02_moe_and_baseline_features.tar.gz
#     03_retrieval_metrics_and_reports.tar.gz
#     04_phase2_diamond_gap_product.tar.gz
#     05_hmmer_pfam_labels.tar.gz
#     github_safe/

set -euo pipefail

INCLUDE_SHARDS="${INCLUDE_SHARDS:-0}"
INCLUDE_TOPK="${INCLUDE_TOPK:-0}"
INCLUDE_GENOMES="${INCLUDE_GENOMES:-0}"
DRY_RUN="${DRY_RUN:-0}"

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
INDEX="${OUT_ROOT}/README_START_HERE.md"
SUMS="${OUT_ROOT}/CHECKSUMS.sha256"

# Clear bucket names (also used as tar basenames)
B00="00_docs_talks_figures"
B01="01_cds_sequences_labels_splits"
B02="02_moe_and_baseline_features"
B03="03_retrieval_metrics_and_reports"
B04="04_phase2_diamond_gap_product"
B05="05_hmmer_pfam_labels"

GIT_SHA="unknown"
GIT_BRANCH="unknown"
if command -v git >/dev/null 2>&1 && git -C "${REPO_DIR}" rev-parse HEAD >/dev/null 2>&1; then
  GIT_SHA="$(git -C "${REPO_DIR}" rev-parse HEAD)"
  GIT_BRANCH="$(git -C "${REPO_DIR}" rev-parse --abbrev-ref HEAD)"
fi

echo "=============================================="
echo " LeAnn handover packer"
echo " repo:   ${REPO_DIR}"
echo " git:    ${GIT_BRANCH} @ ${GIT_SHA}"
echo " dry:    ${DRY_RUN}"
echo " shards: ${INCLUDE_SHARDS}  topk: ${INCLUDE_TOPK}  genomes: ${INCLUDE_GENOMES}"
echo "=============================================="

if [ "${DRY_RUN}" = "1" ]; then
  echo ""
  echo "=== DRY RUN: sizes of key LRC paths (nothing written) ==="
  for p in \
    phase0/cds \
    phase0/cds_phase2 \
    phase0/labels \
    phase0/labels_phase2 \
    phase0/identity \
    phase0/identity_phase2 \
    phase0/features \
    phase0/features_phase2 \
    phase0/features/routing_shards \
    phase0/retrieval \
    phase0/retrieval_phase2 \
    phase0/diamond \
    phase0/diamond_phase2 \
    phase0/reports \
    phase0/genomes \
    phase0/data/pfam \
    phase0/.scratch/hmmer_phase2 \
    phase0/.scratch/hmmer_phase2_resume \
    team_reviews
  do
    if [ -e "${REPO_DIR}/${p}" ]; then
      du -sh "${REPO_DIR}/${p}" 2>/dev/null || true
    else
      echo "MISSING  ${p}"
    fi
  done
  echo ""
  echo "Critical files:"
  for f in \
    phase0/cds/cds_metadata.tsv \
    phase0/cds/protein_sequences.faa \
    phase0/cds/cds_vectors.npz \
    phase0/features/F1.npy \
    phase0/features/F7.npy \
    phase0/features/F9.npy \
    phase0/features/feature_manifest.json \
    phase0/data/phase2_panel_genomes.tsv \
    phase0/cds_phase2/cds_metadata.tsv \
    phase0/labels_phase2/family_labels_hmmer.tsv \
    phase0/retrieval/moe_native_metrics.tsv
  do
    if [ -e "${REPO_DIR}/${f}" ]; then
      ls -lh "${REPO_DIR}/${f}"
    else
      echo "MISSING_CRITICAL  ${f}"
    fi
  done
  echo ""
  echo "Next: run without DRY_RUN=1 (add INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1 for full pack)."
  exit 0
fi

mkdir -p "${STAGING}/${B00}" "${STAGING}/${B01}" "${STAGING}/${B02}" \
         "${STAGING}/${B03}" "${STAGING}/${B04}" "${STAGING}/${B05}" \
         "${SAFE}/team_reviews/artifacts" "${SAFE}/phase0/reports" "${SAFE}/phase0/retrieval"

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

write_label() {
  local bucket="$1"
  local title="$2"
  local desc="$3"
  cat > "${STAGING}/${bucket}/LABEL.txt" <<EOF
ARCHIVE: ${bucket}.tar.gz
TITLE: ${title}
DESCRIPTION: ${desc}
GIT: ${GIT_BRANCH} @ ${GIT_SHA}
CREATED_UTC: $(date -u +%Y-%m-%dT%H:%M:%SZ)
SEE_ALSO: README_START_HERE.md in parent folder; team_reviews/handover/PROJECT_FULL_REPORT.md
EOF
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

# ----- 00 docs / talks / figures -----
echo ">>> ${B00}"
write_label "${B00}" "Docs, talks, posters, figures, sealed artifacts" \
  "Presentations, HANDOVER, full project report, team_reviews tips, talk figures, sealed JSON/MD artifacts."
for f in HANDOVER.md seal.md \
  team_reviews/handover/PROJECT_FULL_REPORT.md \
  team_reviews/handover/DATA_STATUS.md
do
  copy_path "${f}" "${B00}" || true
done
copy_tree_if team_reviews "${B00}" || true
copy_tree_if phase0/reports/figures "${B00}" || true
for f in \
  phase0/reports/team_talk_15min_jgi.pptx \
  phase0/reports/team_talk_15min_script.md \
  phase0/reports/team_status_report.html \
  phase0/reports/team_status_report.pptx \
  phase0/reports/f9_experiment_report.md \
  Final_Phase0_MoE_Annotation_Plan.pdf
do
  copy_path "${f}" "${B00}" || true
done

# ----- 01 CDS / labels / splits / identity -----
echo ">>> ${B01}"
write_label "${B01}" "Test sequences + known labels + splits + identity" \
  "CDS/protein FASTA, cds_metadata, labels, splits, MMseqs identity clusters (Phase1 + Phase2)."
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
  phase0/data/phase2_panel_genomes.tsv \
  phase0/data/phase2_panel_genomes.provenance.json \
  phase0/data/phase2_candidate_genomes.tsv \
  phase0/data/phase2_candidates.provenance.json
do
  copy_path "${f}" "${B01}" || true
done
copy_tree_if phase0/labels "${B01}" || true
copy_tree_if phase0/labels_phase2 "${B01}" || true
copy_tree_if phase0/splits "${B01}" || true
copy_tree_if phase0/splits_phase2 "${B01}" || true
copy_tree_if phase0/identity "${B01}" || true
copy_tree_if phase0/identity_phase2 "${B01}" || true
if [ "${INCLUDE_GENOMES}" = "1" ]; then
  copy_tree_if phase0/genomes "${B01}" || true
fi

# ----- 02 MoE + baseline features -----
echo ">>> ${B02}"
write_label "${B02}" "MoE feature matrices + composition baselines" \
  "F1–F9 .npy (expensive GPU), BC* baselines, feature_manifest; optional routing_shards."
for f in \
  phase0/features/F1.npy \
  phase0/features/F2.npy \
  phase0/features/F3.npy \
  phase0/features/F4.npy \
  phase0/features/F5.npy \
  phase0/features/F6.npy \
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
  copy_path "${f}" "${B02}" || true
done
if [ -d "${REPO_DIR}/phase0/features" ]; then
  mkdir -p "${STAGING}/${B02}/phase0/features"
  shopt -s nullglob
  for f in "${REPO_DIR}"/phase0/features/BC*.npz; do
    cp -a "${f}" "${STAGING}/${B02}/phase0/features/"
    echo "OK   phase0/features/$(basename "${f}")" >> "${INV}"
  done
  shopt -u nullglob
fi
copy_tree_if phase0/features_phase2 "${B02}" || true
copy_tree_if phase0/features/routing_merged "${B02}" || true
if [ "${INCLUDE_SHARDS}" = "1" ]; then
  copy_tree_if phase0/features/routing_shards "${B02}" || true
fi

# ----- 03 metrics / reports -----
echo ">>> ${B03}"
write_label "${B03}" "Retrieval metrics (hit@k etc.) + reports" \
  "Metrics TSVs and markdown/JSON summaries. Large top-k/per-query tables only if INCLUDE_TOPK=1."
copy_tree_if phase0/retrieval "${B03}" || true
if [ "${INCLUDE_TOPK}" != "1" ] && [ -d "${STAGING}/${B03}/phase0/retrieval" ]; then
  find "${STAGING}/${B03}/phase0/retrieval" -type f \
    \( -name 'retrieval_topk*.tsv' -o -name '*per_query*.tsv' -o -name 'retrieval_extra_*.tsv' \) \
    -delete 2>/dev/null || true
  echo "NOTE dropped large top-k / per-query TSVs (set INCLUDE_TOPK=1 to keep)" >> "${INV}"
fi
copy_tree_if phase0/reports "${B03}" || true
copy_tree_if team_reviews/artifacts "${B03}" || true
copy_path seal.md "${B03}" || true
copy_path HANDOVER.md "${B03}" || true
copy_path team_reviews/handover/PROJECT_FULL_REPORT.md "${B03}" || true

# ----- 04 Phase2 DIAMOND / gaps -----
echo ">>> ${B04}"
write_label "${B04}" "Phase2 DIAMOND + gap product outputs" \
  "diamond/, diamond_phase2/, retrieval_phase2/, calibration/, atlas/ — product B/C/E inputs."
copy_tree_if phase0/diamond "${B04}" || true
copy_tree_if phase0/diamond_phase2 "${B04}" || true
copy_tree_if phase0/retrieval_phase2 "${B04}" || true
copy_tree_if phase0/calibration "${B04}" || true
copy_tree_if phase0/atlas "${B04}" || true

# ----- 05 HMMER -----
echo ">>> ${B05}"
write_label "${B05}" "HMMER Pfam domtbl + Phase2 family labels" \
  "Expensive hmmscan outputs (partial/remaining/merged) and labels_phase2. Refresh after resume job finishes."
if [ -d "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume" ]; then
  mkdir -p "${STAGING}/${B05}/phase0/.scratch/hmmer_phase2_resume"
  for f in pfam.partial.domtblout pfam.remaining.domtblout pfam.merged.domtblout \
           done_ids.txt remaining.faa run_resume.sh submit.sbatch; do
    if [ -e "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume/${f}" ]; then
      cp -a "${REPO_DIR}/phase0/.scratch/hmmer_phase2_resume/${f}" \
        "${STAGING}/${B05}/phase0/.scratch/hmmer_phase2_resume/"
      echo "OK   phase0/.scratch/hmmer_phase2_resume/${f}" >> "${INV}"
    else
      echo "MISS phase0/.scratch/hmmer_phase2_resume/${f}" >> "${INV}"
    fi
  done
fi
if [ -f "${REPO_DIR}/phase0/.scratch/hmmer_phase2/pfam.domtblout" ]; then
  mkdir -p "${STAGING}/${B05}/phase0/.scratch/hmmer_phase2"
  cp -a "${REPO_DIR}/phase0/.scratch/hmmer_phase2/pfam.domtblout" \
    "${STAGING}/${B05}/phase0/.scratch/hmmer_phase2/"
  echo "OK   phase0/.scratch/hmmer_phase2/pfam.domtblout" >> "${INV}"
fi
copy_tree_if phase0/labels_phase2 "${B05}" || true
if [ "${INCLUDE_GENOMES}" = "1" ] && [ -f "${REPO_DIR}/phase0/data/pfam/Pfam-A.hmm" ]; then
  copy_path phase0/data/pfam/Pfam-A.hmm "${B05}" || true
else
  echo "NOTE skip Pfam-A.hmm unless INCLUDE_GENOMES=1" >> "${INV}"
fi

# ----- github_safe -----
echo ">>> github_safe"
for f in \
  phase0/retrieval/moe_native_metrics.tsv \
  phase0/retrieval/moe_hard_identity_metrics.tsv \
  phase0/retrieval/f9_native_metrics.tsv \
  phase0/retrieval/f9_hard_identity_metrics.tsv \
  phase0/retrieval/hybrid_sweeps_metrics.tsv \
  phase0/retrieval/retrieval_metrics.tsv \
  phase0/retrieval/retrieval_metrics_sweep.tsv \
  phase0/retrieval/head_to_head_metrics.tsv \
  phase0/reports/moe_native_summary.md \
  phase0/reports/moe_hard_identity_summary.md \
  phase0/reports/geometry_retrieval_summary.json \
  phase0/reports/geometry_retrieval_summary.md \
  phase0/reports/metrics_test.json \
  phase0/reports/metrics_calibration.json \
  phase0/features/feature_manifest.json \
  seal.md \
  HANDOVER.md \
  team_reviews/handover/PROJECT_FULL_REPORT.md \
  team_reviews/handover/DATA_STATUS.md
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

# ----- tarballs -----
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

tar_one "${B00}"
tar_one "${B01}"
tar_one "${B02}"
tar_one "${B03}"
tar_one "${B04}"
tar_one "${B05}"

(
  cd "${OUT_ROOT}"
  sha256sum README_START_HERE.md INVENTORY.txt ./*.tar.gz 2>/dev/null || true
  if [ -d github_safe ]; then
    find github_safe -type f | sort | xargs -r sha256sum
  fi
) > "${SUMS}" || true

MISS_COUNT="$(grep -c '^MISS ' "${INV}" || true)"
OK_COUNT="$(grep -c '^OK   ' "${INV}" || true)"

{
  echo "# START HERE — LeAnn handover package"
  echo ""
  echo "- **Folder:** \`$(basename "${OUT_ROOT}")\`"
  echo "- **created_utc:** $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "- **git:** \`${GIT_BRANCH}\` @ \`${GIT_SHA}\`"
  echo "- **source_host_path:** \`${REPO_DIR}\`"
  echo "- **copied OK:** ${OK_COUNT} | **missing paths:** ${MISS_COUNT}"
  echo ""
  echo "## Read these first"
  echo ""
  echo "1. \`HANDOVER.md\` (checklist) — also inside \`${B00}.tar.gz\`"
  echo "2. \`team_reviews/handover/PROJECT_FULL_REPORT.md\` (narrative + script catalog)"
  echo "3. \`INVENTORY.txt\` (every OK/MISS path)"
  echo "4. Each tarball’s \`LABEL.txt\`"
  echo ""
  echo "## Archives (upload all to Google Drive)"
  echo ""
  echo "| Archive | What LeAnn gets |"
  echo "|---------|-----------------|"
  echo "| \`${B00}.tar.gz\` | Docs, talks, posters, figures, sealed artifacts |"
  echo "| \`${B01}.tar.gz\` | CDS/protein sequences, metadata, labels, splits, identity |"
  echo "| \`${B02}.tar.gz\` | MoE F1–F9 + BC baselines (GPU-expensive) |"
  echo "| \`${B03}.tar.gz\` | hit@k / metrics / reports |"
  echo "| \`${B04}.tar.gz\` | Phase2 DIAMOND + gap product outputs |"
  echo "| \`${B05}.tar.gz\` | HMMER Pfam domtbl + Phase2 family labels |"
  echo ""
  echo "## Restore into a repo clone"
  echo ""
  echo '```bash'
  echo "cd /path/to/genomeocean-moe-j"
  echo "tar -xzf ${B00}.tar.gz"
  echo "tar -xzf ${B01}.tar.gz"
  echo "tar -xzf ${B02}.tar.gz"
  echo "tar -xzf ${B03}.tar.gz"
  echo "tar -xzf ${B04}.tar.gz"
  echo "tar -xzf ${B05}.tar.gz"
  echo '```'
  echo ""
  echo "## Laptop / Drive note"
  echo ""
  echo "These archives are intended for **Google Drive** (or laptop staging). Do **not** git-push \`*.npy\` / \`*.faa\` / huge top-k TSVs."
  echo "512 GB free on a laptop is enough for a full pack (\`INCLUDE_SHARDS=1 INCLUDE_TOPK=1 INCLUDE_GENOMES=1\`)."
  echo ""
  echo "## Critical missing paths"
  echo ""
  echo '```'
  grep '^MISS \|^MISSING_CRITICAL' "${INV}" | head -100 || echo "(none listed)"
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
    phase0/cds/cds_vectors.npz \
    phase0/features/F1.npy \
    phase0/features/F7.npy \
    phase0/features/F9.npy \
    phase0/features/feature_manifest.json \
    phase0/data/phase2_panel_genomes.tsv \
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

# checksums were written before README existed; refresh
(
  cd "${OUT_ROOT}"
  sha256sum README_START_HERE.md INVENTORY.txt ./*.tar.gz 2>/dev/null || true
  if [ -d github_safe ]; then
    find github_safe -type f | sort | xargs -r sha256sum
  fi
) > "${SUMS}"

rm -rf "${STAGING}"

echo ""
echo "DONE: ${OUT_ROOT}"
echo "Open: ${INDEX}"
echo "Missing path lines: ${MISS_COUNT}"
echo ""
echo "Upload this folder to Google Drive (or download to laptop first)."
echo "Full narrative: team_reviews/handover/PROJECT_FULL_REPORT.md"
