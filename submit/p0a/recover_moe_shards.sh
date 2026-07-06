#!/usr/bin/env bash
# Promote mis-saved routing shards (*.npz.tmp.npz) after the numpy double-extension bug.
#
# Usage (LRC login node):
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash submit/p0a/recover_moe_shards.sh          # check only
#   bash submit/p0a/recover_moe_shards.sh --apply  # promote + remove orphans
#
# Safe to re-run: skips genomes that already have a good extended .npz.

set -euo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "${REPO_DIR}"

APPLY=0
if [ "${1:-}" = "--apply" ]; then
    APPLY=1
fi

source "${REPO_DIR}/phase0/p0a/env.sh"

SHARDS="${REPO_DIR}/phase0/features/routing_shards"
MODEL="moe_f1"
fail=0
promote=0
ok=0

echo "=== MoE shard recovery (apply=${APPLY}) ==="
echo "SHARDS=${SHARDS}"
echo ""

for d in "${SHARDS}"/*/; do
    [ -d "${d}" ] || continue
    g=$(basename "${d}")
    mis="${d}${MODEL}_fingerprints.npz.tmp.npz"
    out="${d}${MODEL}_fingerprints.npz"
    meta="${d}${MODEL}_metadata.json"

    if [ ! -f "${mis}" ]; then
        if [ -f "${out}" ] && "${PYTHON}" -c "
import numpy as np, sys
z = np.load('${out}')
sys.exit(0 if all(k in z.files for k in ('fingerprints','f3','f4','f5')) else 1)
" 2>/dev/null; then
            echo "  OK   ${g} (extended .npz already in place)"
            ok=$((ok + 1))
        else
            echo "  SKIP ${g} (no .npz.tmp.npz to recover)"
        fi
        continue
    fi

    if [ ! -f "${meta}" ]; then
        echo "  FAIL ${g} (missing metadata.json)"
        fail=$((fail + 1))
        continue
    fi

    read -r n_fp n_meta <<< "$("${PYTHON}" -c "
import numpy as np, json
z = np.load('${mis}')
m = json.load(open('${meta}'))
print(len(z['fingerprints']), len(m))
")"

    if [ "${n_fp}" != "${n_meta}" ]; then
        echo "  FAIL ${g} row mismatch fp=${n_fp} meta=${n_meta}"
        fail=$((fail + 1))
        continue
    fi

    if [ "${APPLY}" -eq 1 ]; then
        mv -f "${mis}" "${out}"
        rm -f "${d}${MODEL}_fingerprints.npz.tmp" 2>/dev/null || true
        echo "  FIXED ${g} (fp=${n_fp}, keys f3/f4/f5)"
        promote=$((promote + 1))
    else
        echo "  READY ${g} (fp=${n_fp}, would promote ${mis})"
        promote=$((promote + 1))
    fi
done

echo ""
echo "summary: ok=${ok} ready_or_fixed=${promote} fail=${fail}"
if [ "${fail}" -gt 0 ]; then
    echo "Fix failures before merge."
    exit 1
fi
if [ "${APPLY}" -eq 0 ] && [ "${promote}" -gt 0 ]; then
    echo "Re-run with --apply to promote shards."
elif [ "${APPLY}" -eq 1 ] && [ "${promote}" -gt 0 ]; then
    echo "Shards promoted — safe to run: sbatch submit/p0a/run_moe_merge_features.sh"
fi
