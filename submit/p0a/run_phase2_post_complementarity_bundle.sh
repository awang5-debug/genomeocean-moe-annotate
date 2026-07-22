#!/bin/bash
# Submit the post-complementarity LRC bundle with Slurm dependencies.
#
# Amended order (reviewer thorough critique):
#   1) Phase2 HMMER family/Pfam labels (+ metadata merge + .bak)
#   2) Gap family retrieval (Phase2-only labels; fail-closed)
#   3) Gap metric sensitivity (family MV + hit@10 + precision@10)
#   4) Remote-identity join (no-hit = empty, not 0.0)
#   5) FORCE_REBIND DIAMOND_BC3 reseal
#   6) Concordant refresh (Q2 multidomain + remote slice + R_family)
#   7) Workstream E decision package
#
# Usage (from repo root on LRC) — tipped overnight:
#   export REMOTE_MIN_HIT_RATE=0.90
#   bash submit/p0a/run_phase2_post_complementarity_bundle.sh
#
# Tip: team_reviews/2026-07-22_overnight_family_remote_E_tip.md
# (Umbrella defaults REMOTE_MIN_HIT_RATE to 0.90 if unset.)
#
# Skip stages via env (comma-separated names):
#   SKIP_STAGES=hmmer,family_retrieval bash submit/p0a/run_phase2_post_complementarity_bundle.sh
#
# Dry-run:
#   DRY_RUN=1 bash submit/p0a/run_phase2_post_complementarity_bundle.sh
#
# Wall expectations: HMMER ≤48h; remote MMseqs ≤24h; family retrieval ≤12h; rest short.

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
  export FAMILY_MODE=family_retrieval
  submit metric_sensitivity \
    --export=ALL \
    submit/p0a/run_gap_metric_sensitivity.sh
fi

if ! should_skip remote_join; then
  # Packaging honesty: tipped overnight requires ≥0.90 (acceptance 2026-07-21).
  export REMOTE_MIN_HIT_RATE="${REMOTE_MIN_HIT_RATE:-0.90}"
  echo "REMOTE_MIN_HIT_RATE=${REMOTE_MIN_HIT_RATE}"
  submit remote_join \
    --export=ALL \
    submit/p0a/run_join_remote_identity.sh
fi

if ! should_skip reseal; then
  export FORCE_REBIND=1
  submit reseal \
    --export=ALL \
    submit/p0a/run_diamond_bc3_confirm_seal.sh
fi

if ! should_skip concordant_refresh; then
  submit concordant_refresh submit/p0a/run_moe_concordant_rescue_dossier.sh
fi

if ! should_skip decision_package; then
  submit decision_package submit/p0a/run_phase2_decision_package.sh
fi

echo "BANNER: bundle chain submitted (last_job=${LAST_JOB:-none})"
echo "Monitor: squeue -u \$USER"
echo "After finish: rsync decision package + seals + gap_metric_sensitivity + concordant dossier"
