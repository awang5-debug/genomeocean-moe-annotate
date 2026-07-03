#!/usr/bin/env bash
# Verify MoE smoke prerequisites on LRC before sbatch.
#
# Usage:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash submit/p0a/check_moe_prereqs.sh

set -euo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "${REPO_DIR}"

echo "REPO_DIR=${REPO_DIR}"
echo ""

fail=0
ok()   { echo "  OK   $*"; }
miss() { echo "  MISS $*"; fail=1; }

echo "=== Code (smoke scripts) ==="
for f in \
    submit/p0a/run_moe_smoke.sh \
    phase0/p0a/07_select_smoke_subset.py \
    phase0/p0a/07_package_f1_smoke.py \
    eval/eval_routing_fingerprint.py; do
    if [ -f "${REPO_DIR}/${f}" ]; then ok "${f}"; else miss "${f}"; fi
done

echo ""
echo "=== CPU pipeline outputs ==="
for f in \
    phase0/cds/cds_metadata.tsv \
    phase0/genomes/fasta \
    phase0/genomes/gff3; do
    if [ -e "${REPO_DIR}/${f}" ]; then ok "${f}"; else miss "${f}"; fi
done

echo ""
echo "=== MoE checkpoint (try known paths) ==="
CKPT="${MOE_CHECKPOINT:-}"
if [ -n "${CKPT}" ] && [ -d "${CKPT}" ]; then
    ok "MOE_CHECKPOINT=${CKPT}"
else
    FOUND=""
    for c in \
        "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/lr_match_dropout05/stage1/step-step=49999" \
        "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/pilot4_dropout05/stage1/step-step=49999" \
        "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/main_dropout05/stage1/step-step=49999"; do
        if [ -d "${c}" ]; then
            ok "${c}"
            FOUND="${c}"
        else
            echo "  ---- not found: ${c}"
        fi
    done
    if [ -z "${FOUND}" ]; then
        miss "No MoE checkpoint found. Ask Junho or set MOE_CHECKPOINT."
    else
        echo ""
        echo "  Suggested export:"
        echo "    export MOE_CHECKPOINT=${FOUND}"
    fi
fi

echo ""
echo "=== NeMo container ==="
SIF="${NEMO_SIF:-}"
if [ -n "${SIF}" ] && [ -f "${SIF}" ]; then
    ok "NEMO_SIF=${SIF}"
else
    FOUND_SIF=""
    for s in \
        "${REPO_DIR}/nemo_25.09.sif" \
        "/global/scratch/users/junhohong2028/genomeocean_moe/nemo_25.09.sif" \
        "/global/scratch/users/junhohong2028/genomeocean-moe/nemo_25.09.sif" \
        "/global/scratch/users/junhohong2028/nemo_25.09.sif"; do
        if [ -f "${s}" ]; then
            ok "${s}"
            FOUND_SIF="${s}"
        else
            echo "  ---- not found: ${s}"
        fi
    done
    if [ -z "${FOUND_SIF}" ]; then
        miss "No nemo_25.09.sif found. Copy from Junho or build locally."
    else
        echo ""
        echo "  Suggested export:"
        echo "    export NEMO_SIF=${FOUND_SIF}"
    fi
fi

echo ""
echo "=== GPU partitions (from sinfo) ==="
sinfo -o "%P %G" 2>/dev/null | grep -i gpu || echo "  (sinfo unavailable on this node)"

echo ""
if [ "${fail}" -eq 0 ]; then
    echo "All required checks passed (or suggestions printed above)."
else
    echo "Some checks failed — fix above before sbatch."
    exit 1
fi
