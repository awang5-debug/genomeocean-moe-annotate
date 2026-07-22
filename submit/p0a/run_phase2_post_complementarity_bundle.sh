#!/bin/bash
# Submit the post-complementarity LRC bundle with Slurm dependencies.
#
# Order:
#   1) Phase2 HMMER family/Pfam labels (+ metadata merge)
#   2) Gap family retrieval (Workstream A mode b)
#   3) Gap metric sensitivity (FAMILY_MODE=family_retrieval)
#   4) Remote-identity join onto DIAMOND confirm preds
#   5) FORCE_REBIND DIAMOND_BC3 reseal (external_packaging_complete)
#   6) Workstream E decision package
#
# Usage (from repo root on LRC):
#   bash submit/p0a/run_phase2_post_complementarity_bundle.sh
#
# Skip stages via env (comma-separated names):
#   SKIP_STAGES=hmmer,family_retrieval bash submit/p0a/run_phase2_post_complementarity_bundle.sh
#
# Dry-run (print sbatch lines only):
#   DRY_RUN=1 bash submit/p0a/run_phase2_post_complementarity_bundle.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
mkdir -p phase0/logs

SKIP_STAGES="${SKIP_STAGES:-}"
DRY_RUN="${DRY_RUN:-0}"

should_skip() {
  case ",${SKIP_STAGES}," in
    *",$1,"*) return 0 ;;
    *) return 1 ;;
  esac
}

submit() {
  local name="$1"
  shift
  local dep="${LAST_JOB:-}"
  local args=("$@")
  if [ -n "${dep}" ]; then
    args=(--dependency="afterok:${dep}" "${args[@]}")
  fi
  if [ "${DRY_RUN}" = "1" ]; then
    echo "DRY_RUN sbatch ${args[*]}  # stage=${name} after=${dep:-none}"
    LAST_JOB="dry_${name}"
    return 0
  fi
  local jid
  jid="$(sbatch --parsable "${args[@]}")"
  echo "submitted ${name} job_id=${jid} dependency=${dep:-none}"
  LAST_JOB="${jid}"
}

LAST_JOB=""

if ! should_skip hmmer; then
  submit hmmer submit/p0a/run_phase2_traditional_labels.sh
fi

if ! should_skip family_retrieval; then
  submit family_retrieval submit/p0a/run_gap_family_retrieval_confirm.sh
fi

if ! should_skip metric_sensitivity; then
  # FAMILY_MODE must be visible inside the batch script
  export FAMILY_MODE=family_retrieval
  submit metric_sensitivity \
    --export=ALL \
    submit/p0a/run_gap_metric_sensitivity.sh
fi

if ! should_skip remote_join; then
  submit remote_join submit/p0a/run_join_remote_identity.sh
fi

if ! should_skip reseal; then
  export FORCE_REBIND=1
  submit reseal \
    --export=ALL \
    submit/p0a/run_diamond_bc3_confirm_seal.sh
fi

if ! should_skip decision_package; then
  submit decision_package submit/p0a/run_phase2_decision_package.sh
fi

echo "BANNER: bundle chain submitted (last_job=${LAST_JOB:-none})"
echo "Monitor: squeue -u \$USER"
echo "After finish: rsync artifacts back to Dori (decision package + seals + gap_metric_sensitivity)"
