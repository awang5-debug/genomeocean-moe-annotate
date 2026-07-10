#!/usr/bin/env bash
# Sync MoE smoke scripts from Dori → LRC with correct directory layout.
#
# Run on LRC:
#   export REPO_DIR=/global/scratch/users/awang5/genomeocean-moe-j
#   bash phase0/p0a/sync_moe_smoke_from_dori.sh
#
# Or from Dori (push):
#   bash phase0/p0a/sync_moe_smoke_from_dori.sh push

set -euo pipefail

DORI="awang5@jgi-interactive05.jgi.lbl.gov"
DORI_REPO="/clusterfs/jgi/groups/gentech/homes/awang5/genomeocean-moe-j"
REPO_DIR="${REPO_DIR:-/global/scratch/users/awang5/genomeocean-moe-j}"

FILES=(
    submit/p0a/run_moe_smoke.sh
    submit/p0a/check_moe_prereqs.sh
    phase0/p0a/07_select_smoke_subset.py
    phase0/p0a/07_package_f1_smoke.py
    eval/eval_routing_fingerprint.py
)

if [ "${1:-pull}" = "push" ]; then
    echo ">>> push Dori → LRC"
    for f in "${FILES[@]}"; do
        rsync -avP "${DORI_REPO}/${f}" "${DORI}:${REPO_DIR}/${f}"
    done
else
    echo ">>> pull Dori → ${REPO_DIR}"
    mkdir -p "${REPO_DIR}/submit/p0a" "${REPO_DIR}/phase0/p0a" "${REPO_DIR}/eval"
    for f in "${FILES[@]}"; do
        rsync -avP "${DORI}:${DORI_REPO}/${f}" "${REPO_DIR}/${f}"
    done
fi

echo "Done. Verify:"
for f in "${FILES[@]}"; do
    [ -f "${REPO_DIR}/${f}" ] && echo "  OK ${f}" || echo "  MISS ${f}"
done
