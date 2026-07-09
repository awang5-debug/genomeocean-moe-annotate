#!/usr/bin/env bash
# Pre-flight checks before submitting run_moe_overnight.sh (run on LRC login node).
#
# Usage:
#   cd /global/scratch/users/awang5/genomeocean-moe-j
#   bash submit/p0a/check_moe_overnight.sh

set -euo pipefail

REPO_DIR="${REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "${REPO_DIR}"

fail=0
ok()   { echo "  OK   $*"; }
warn() { echo "  WARN $*"; }
miss() { echo "  FAIL $*"; fail=1; }

echo "=== MoE overnight preflight ==="
echo "REPO_DIR=${REPO_DIR}"
echo ""

source "${REPO_DIR}/phase0/p0a/env.sh"
source "${REPO_DIR}/submit/lib/moe_env.sh"

if [ -z "${PYTHON:-}" ] || ! "${PYTHON}" -c "import numpy" 2>/dev/null; then
    miss "PYTHON with numpy not available (got: ${PYTHON:-unset})"
else
    ok "PYTHON=${PYTHON} (numpy import OK)"
fi

echo ""
echo "=== Required scripts ==="
for f in \
    submit/p0a/run_moe_overnight.sh \
    submit/p0a/run_moe_overnight_f9.sh \
    submit/p0a/recover_moe_shards.sh \
    submit/p0a/run_moe_extract_genome.sh \
    submit/p0a/run_moe_merge_features.sh \
    submit/p0a/run_moe_eval_native.sh \
    submit/p0a/run_moe_eval_hard_identity.sh \
    submit/p0a/run_moe_eval_f9_native.sh \
    submit/p0a/run_moe_eval_f9_hard_identity.sh \
    submit/p0a/run_moe_eval_hybrid_sweeps.sh \
    submit/p0a/run_moe_post_rigorous.sh \
    submit/p0a/run_phase0_closeout.sh \
    submit/p0a/run_validation_phase0.sh \
    submit/p0a/run_annotate_moe.sh \
    submit/p0a/backup_p0a_bundle.sh \
    phase0/p0a/07_merge_routing_shards.py \
    phase0/p0a/07_align_moe_views.py \
    phase0/p0a/07_compute_f7.py \
    phase0/p0a/07_compute_f9.py \
    phase0/p0a/07_verify_moe_features.py \
    phase0/p0a/20_f9_reviewer_diagnostics.py \
    phase0/p0a/21_f1f7_rigorous_summary.py \
    phase0/p0a/22_stratified_broad_retrieval.py \
    phase0/p0a/24_phase0_milestone_signoff.py \
    phase0/p0a/08_retrieval.py \
    phase0/p0a/12_annotate_queries.py \
    phase0/p0a/18_moe_native_summary.py \
    phase0/p0a/19_moe_hard_identity_summary.py \
    eval/eval_routing_fingerprint.py; do
    if [ -f "${REPO_DIR}/${f}" ]; then ok "${f}"; else miss "${f}"; fi
done

echo ""
echo "=== GPU / container ==="
SIF_OK=0
for s in "${NEMO_SIF}" \
    "${REPO_DIR}/nemo_25.09.sif" \
    "/global/scratch/users/junhohong2028/genomeocean_moe/nemo_25.09.sif"; do
    if [ -f "${s}" ]; then ok "NEMO_SIF=${s}"; SIF_OK=1; break; fi
done
[ "${SIF_OK}" -eq 1 ] || miss "No NeMo container (.sif) found"

CKPT_OK=0
for c in "${MOE_CHECKPOINT}" \
    "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/lr_match_dropout05/stage1/step-step=49999" \
    "/global/scratch/users/junhohong2028/genomeocean_moe/outputs/pilot4_dropout05/stage1/step-step=49999"; do
    if [ -d "${c}" ]; then ok "MOE_CHECKPOINT=${c}"; CKPT_OK=1; break; fi
done
[ "${CKPT_OK}" -eq 1 ] || miss "No MoE checkpoint directory found"

echo ""
echo "=== CPU pipeline inputs ==="
for f in phase0/cds/cds_metadata.tsv phase0/cds/cds_vectors.npz; do
    [ -f "${REPO_DIR}/${f}" ] && ok "${f}" || miss "${f}"
done

N_GENOMES=$(find "${REPO_DIR}/phase0/genomes/fasta" -name '*.fna' 2>/dev/null | wc -l)
N_GFF=$(find "${REPO_DIR}/phase0/genomes/gff3" -name '*.gff3' -o -name '*.gff' 2>/dev/null | wc -l)
echo "  genomes (fasta): ${N_GENOMES}"
echo "  gff annotations: ${N_GFF}"

if [ "${N_GENOMES}" -eq 0 ]; then
    miss "no genomes under phase0/genomes/fasta"
elif [ "${N_GENOMES}" -ne 20 ]; then
    warn "expected 20 genomes for --array=0-19; found ${N_GENOMES} (update array in run_moe_extract_genome.sh)"
fi

# Per-genome fasta/gff pairing
while IFS= read -r fna; do
    base=$(basename "${fna}" .fna)
    if [ ! -f "${REPO_DIR}/phase0/genomes/gff3/${base}.gff3" ] \
            && [ ! -f "${REPO_DIR}/phase0/genomes/gff3/${base}.gff" ]; then
        miss "missing gff for genome ${base}"
    fi
done < <(find "${REPO_DIR}/phase0/genomes/fasta" -name '*.fna' | sort)

echo ""
echo "=== Feature cache (informational) ==="
FEAT="${REPO_DIR}/phase0/features"
for v in F1 F2 F3 F4 F5 F7 F9 F9_300 F9_600 F9_900; do
    if [ -f "${FEAT}/${v}.npy" ]; then
        ok "${v}.npy present"
    elif [ "${v}" = "F9" ] || [[ "${v}" == F9_* ]]; then
        warn "${v}.npy absent — F9 eval scripts soft-degrade; need GPU re-extract for real F9"
    elif [ "${v}" = "F1" ] || [ "${v}" = "F2" ]; then
        warn "${v}.npy absent (required before CPU-only eval)"
    else
        warn "${v}.npy absent"
    fi
done

echo ""
echo "=== Extended F3/F4/F5/F9 export in eval script ==="
if grep -q 'f3=f3_arr' "${REPO_DIR}/eval/eval_routing_fingerprint.py" \
        && grep -q 'f9_300=' "${REPO_DIR}/eval/eval_routing_fingerprint.py" \
        && grep -q 'atomic_savez_compressed' "${REPO_DIR}/eval/eval_routing_fingerprint.py"; then
    ok "eval_routing_fingerprint.py exports f3/f4/f5/f9_* with atomic NPZ write"
else
    miss "eval_routing_fingerprint.py missing extended export or atomic save"
fi

echo ""
echo "=== Atomic NPZ save regression test ==="
if "${PYTHON}" "${REPO_DIR}/phase0/tests/test_atomic_npz_save.py" 2>/dev/null; then
    ok "test_atomic_npz_save.py"
else
    miss "atomic NPZ save test failed — fix before GPU submit"
fi

echo ""
echo "=== Python syntax ==="
while IFS= read -r py; do
    if ! "${PYTHON}" -m py_compile "${py}" 2>/dev/null; then
        miss "syntax error: ${py#${REPO_DIR}/}"
    fi
done < <(find "${REPO_DIR}/phase0/p0a" -maxdepth 1 -name '*.py' | sort)
ok "phase0/p0a/*.py compile"

echo ""
echo "=== Integration test (local mock) ==="
if "${PYTHON}" "${REPO_DIR}/phase0/tests/test_moe_pipeline_integration.py" 2>/dev/null; then
    ok "test_moe_pipeline_integration.py"
else
    miss "integration test failed — fix before overnight submit"
fi

echo ""
if [ "${fail}" -eq 0 ]; then
    echo "Preflight PASSED"
    echo "  F1–F7 overnight:  bash submit/p0a/run_moe_overnight.sh"
    echo "  F9 overnight:     bash submit/p0a/run_moe_overnight_f9.sh  (GPU re-extract required)"
    echo "  Phase 0 closeout: bash submit/p0a/run_phase0_closeout.sh  (CPU; hybrid+reports)"
else
    echo "Preflight FAILED — fix issues above before submitting."
    exit 1
fi
