# LRC-era helper to restore Phase1C artifacts from Lawrencium paths.
# Prefer the Google Drive leann_handover_<stamp>/ pack for durable handoff (see HANDOVER.md).

#!/usr/bin/env bash
# Restore Phase 1C G1 per-query artifacts from LRC into this Dori checkout.
# Run on a host that can read the LRC scratch path (or after rsync).
#
# Usage:
#   bash phase0/p0a/restore_phase1c_artifacts_from_lrc.sh
#   PHASE1C_LRC_REPO=/path/to/lrc/checkout bash phase0/p0a/restore_phase1c_artifacts_from_lrc.sh
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO}"
LRC="${PHASE1C_LRC_REPO:-/global/scratch/users/awang5/genomeocean-moe-j}"
PYTHON="${PYTHON:-python3.11}"

if [ ! -d "${LRC}/phase0" ]; then
  echo "ERROR: LRC repo not readable at ${LRC}" >&2
  echo "Copy manually, e.g.:" >&2
  echo "  rsync -av \\" >&2
  echo "    ${LRC}/phase0/retrieval/geometry_g1_* \\" >&2
  echo "    ${REPO}/phase0/retrieval/" >&2
  exit 1
fi

"${PYTHON}" phase0/p0a/51_phase1c_artifact_manifest.py \
  --repo "${REPO}" \
  --lrc-repo "${LRC}" \
  --copy-missing \
  --output phase0/reports/phase1c_durable_artifact_manifest.json

echo "Next: PHASE2_STAGES=win-harm bash submit/p0a/run_phase2_coverage_annotator.sh"
echo "(or: sbatch with PHASE2_STAGES=win-harm)"
