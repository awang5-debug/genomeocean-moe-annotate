#!/bin/bash
#SBATCH --job-name=p0a_moe_merge
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_moe_merge_%j.out
#SBATCH --error=phase0/logs/p0a_moe_merge_%j.err

# Merge routing shards → F1–F7.npy (+ F9_* when present) (CPU).
#
# After GPU array extraction (with updated eval_routing_fingerprint.py):
#   ARRAY=$(sbatch --parsable --partition=es0 submit/p0a/run_moe_extract_genome.sh)
#   sbatch --dependency=afterok:${ARRAY} submit/p0a/run_moe_merge_features.sh
#
# For F9 overnight: REQUIRE_F9=1 sbatch ... run_moe_merge_features.sh
# (or use submit/p0a/run_moe_overnight_f9.sh which exports REQUIRE_F9=1).
#
# If shards only have F1 (old extraction), merge still writes F1/F2 only.

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"

source "${REPO_DIR}/phase0/p0a/env.sh"

SHARDS="${REPO_DIR}/phase0/features/routing_shards"
MERGED="${REPO_DIR}/phase0/features/routing_merged"
MODEL_NAME="moe_f1"
FEATURES="${REPO_DIR}/phase0/features"

echo ">>> merge shards"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_merge_routing_shards.py" \
    --routing_dir "${SHARDS}" \
    --model_name "${MODEL_NAME}" \
    --output_dir "${MERGED}" \
    --output_model_name moe_f1_merged

echo ">>> align F1 to cds_metadata.tsv"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_align_f1_to_metadata.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --routing_dir "${MERGED}" \
    --model_name moe_f1_merged \
    --output "${FEATURES}/F1.npy"

echo ">>> align F3/F4/F5 (if present in merged NPZ)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_align_moe_views.py" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
    --routing_dir "${MERGED}" \
    --model_name moe_f1_merged \
    --output-dir "${FEATURES}"

if [ -f "${FEATURES}/F9_300.npy" ] && [ -f "${FEATURES}/F9_600.npy" ] && [ -f "${FEATURES}/F9_900.npy" ]; then
    echo ">>> F9 = standardized concat(F9_300, F9_600, F9_900)"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f9.py" \
        --f9-300 "${FEATURES}/F9_300.npy" \
        --f9-600 "${FEATURES}/F9_600.npy" \
        --f9-900 "${FEATURES}/F9_900.npy" \
        --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
        --output "${FEATURES}/F9.npy"
    [ -f "${FEATURES}/F9.npy" ] || { echo "ERROR: F9.npy not created" >&2; exit 1; }
else
    echo "WARN: F9_300/600/900 missing after align — shards lack window keys." >&2
    echo "WARN: Continuing with F1–F7 only. Re-extract with current eval_routing_fingerprint.py for F9." >&2
    if [ "${REQUIRE_F9:-0}" = "1" ]; then
        echo "ERROR: REQUIRE_F9=1 but F9 window features missing — aborting." >&2
        exit 1
    fi
fi

echo ">>> F2 (CLR) from F1"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f2.py" \
    --f1 "${FEATURES}/F1.npy" \
    --output "${FEATURES}/F2.npy"

if [ -f "${FEATURES}/F5.npy" ]; then
    echo ">>> F7 = standardized concat(F2, F5)"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f7.py" \
        --f2 "${FEATURES}/F2.npy" \
        --f5 "${FEATURES}/F5.npy" \
        --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv" \
        --output "${FEATURES}/F7.npy"
    [ -f "${FEATURES}/F7.npy" ] || { echo "ERROR: F7.npy not created" >&2; exit 1; }
else
    echo "ERROR: F5.npy missing after merge — GPU re-extract incomplete" >&2
    exit 1
fi

if ls "${FEATURES}"/F1_*.npy >/dev/null 2>&1; then
    echo ">>> F7 pooling variants (F7_max, F7_meanmax, ...)"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_pooling_f7.py" \
        --features-dir "${FEATURES}" \
        --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv"
fi

if [ -f "${FEATURES}/F3.npy" ]; then
    echo ">>> F10 routing confidence from F1/F3"
    "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f10.py" \
        --f1 "${FEATURES}/F1.npy" \
        --f3 "${FEATURES}/F3.npy" \
        --output "${FEATURES}/F10.npy"
fi

echo ">>> feature manifest"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_write_feature_manifest.py" \
    --features-dir "${FEATURES}" \
    --metadata "${REPO_DIR}/phase0/cds/cds_metadata.tsv"

echo ">>> verify features (require F3–F7 after re-extract)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_verify_moe_features.py" \
    --features-dir "${FEATURES}" \
    --routing-shards "${SHARDS}" \
    --routing-merged "${MERGED}" \
    --manifest "${FEATURES}/feature_manifest.json" \
    --require-extended

echo "Done."
ls -lh "${FEATURES}"/F*.npy 2>/dev/null || true
