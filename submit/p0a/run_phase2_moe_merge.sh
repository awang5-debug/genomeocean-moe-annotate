#!/bin/bash
#SBATCH --job-name=p0a_phase2_moe_merge
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=64G
#SBATCH --time=4:00:00
#SBATCH --output=phase0/logs/p0a_phase2_moe_merge_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_moe_merge_%j.err

# Merge Phase 2 MoE routing shards → F1–F7 under features_phase2/.
# Aligns to phase0/cds_phase2/cds_metadata.tsv (not Phase 1C cds/).
#
#   ARRAY=$(sbatch --parsable submit/p0a/run_phase2_moe_extract.sh)
#   sbatch --dependency=afterok:${ARRAY} submit/p0a/run_phase2_moe_merge.sh
#
# If routing_merged already exists (shard merge done), skip re-merge:
#   PHASE2_SKIP_SHARD_MERGE=1 sbatch submit/p0a/run_phase2_moe_merge.sh

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
  REPO_DIR="${SLURM_SUBMIT_DIR}"
else
  REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
export REPO_DIR
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

CDS_DIR="${PHASE2_CDS_DIR:-${REPO_DIR}/phase0/cds_phase2}"
META="${CDS_DIR}/cds_metadata.tsv"
PANEL="${PHASE2_PANEL:-${REPO_DIR}/phase0/data/phase2_panel_genomes.tsv}"
SHARDS="${PHASE2_MOE_SHARDS:-${REPO_DIR}/phase0/features_phase2/routing_shards}"
MERGED="${PHASE2_MOE_MERGED:-${REPO_DIR}/phase0/features_phase2/routing_merged}"
FEATURES="${PHASE2_FEATURES_DIR:-${REPO_DIR}/phase0/features_phase2}"
MODEL_NAME="moe_f1"

mkdir -p phase0/logs "${MERGED}" "${FEATURES}"

echo "=== Phase 2 MoE merge ==="
echo "META=${META}"
echo "PANEL=${PANEL}"
echo "SHARDS=${SHARDS}"
echo "FEATURES=${FEATURES}"

[[ -f "${META}" ]] || { echo "ERROR: missing ${META}" >&2; exit 1; }
[[ -f "${PANEL}" ]] || { echo "ERROR: missing ${PANEL}" >&2; exit 1; }
[[ -d "${SHARDS}" ]] || { echo "ERROR: missing ${SHARDS}" >&2; exit 1; }

N_SHARDS=$(find "${SHARDS}" -mindepth 1 -maxdepth 1 -type d | wc -l)
echo "n_shards=${N_SHARDS}"
EXPECTED_SHARDS="${PHASE2_EXPECTED_SHARDS:-150}"
if [[ "${PHASE2_MOE_SMOKE:-0}" == "1" ]]; then
  EXPECTED_SHARDS="${PHASE2_EXPECTED_SHARDS:-2}"
  echo "SMOKE: expecting ${EXPECTED_SHARDS} shards"
fi
if [[ "${N_SHARDS}" -ne "${EXPECTED_SHARDS}" ]]; then
  echo "ERROR: shard count ${N_SHARDS} != expected ${EXPECTED_SHARDS}" >&2
  echo "ERROR: refuse merge on partial extract (set PHASE2_EXPECTED_SHARDS only if intentional)" >&2
  exit 1
fi

# Shard directory names must match panel genome_id set
"${PYTHON}" - <<PY
import csv, sys
from pathlib import Path
panel = Path("${PANEL}")
shards = Path("${SHARDS}")
want = {r["genome_id"] for r in csv.DictReader(open(panel), delimiter="\t")}
have = {p.name for p in shards.iterdir() if p.is_dir()}
missing = sorted(want - have)
extra = sorted(have - want)
if missing or extra:
    print(f"ERROR: shard/panel mismatch missing={len(missing)} extra={len(extra)}", file=sys.stderr)
    if missing:
        print(f"  missing e.g. {missing[:5]}", file=sys.stderr)
    if extra:
        print(f"  extra e.g. {extra[:5]}", file=sys.stderr)
    sys.exit(1)
bad = [
    g for g in sorted(have)
    if not (shards / g / "moe_f1_fingerprints.npz").is_file()
]
if bad:
    print(f"ERROR: shards missing moe_f1_fingerprints.npz: {bad[:5]}", file=sys.stderr)
    sys.exit(1)
print(f"shard_panel_ok n={len(have)}")
PY

MERGED_NPZ="${MERGED}/moe_f1_merged_fingerprints.npz"
MERGED_META="${MERGED}/moe_f1_merged_metadata.json"
if [[ "${PHASE2_SKIP_SHARD_MERGE:-0}" == "1" ]]; then
  echo ">>> SKIP shard merge (PHASE2_SKIP_SHARD_MERGE=1)"
  [[ -f "${MERGED_NPZ}" && -f "${MERGED_META}" ]] || {
    echo "ERROR: missing ${MERGED_NPZ} or ${MERGED_META}" >&2
    exit 1
  }
  ls -lh "${MERGED_NPZ}" "${MERGED_META}"
else
  echo ">>> merge shards"
  "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_merge_routing_shards.py" \
    --routing_dir "${SHARDS}" \
    --model_name "${MODEL_NAME}" \
    --output_dir "${MERGED}" \
    --output_model_name moe_f1_merged
fi

echo ">>> align F1"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_align_f1_to_metadata.py" \
  --metadata "${META}" \
  --routing_dir "${MERGED}" \
  --model_name moe_f1_merged \
  --output "${FEATURES}/F1.npy" \
  --alignment_tsv "${FEATURES}/f1_alignment.tsv"

echo ">>> align F3/F4/F5 (if present)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_align_moe_views.py" \
  --metadata "${META}" \
  --routing_dir "${MERGED}" \
  --model_name moe_f1_merged \
  --output-dir "${FEATURES}"

echo ">>> F2 from F1"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f2.py" \
  --f1 "${FEATURES}/F1.npy" \
  --output "${FEATURES}/F2.npy"

if [[ -f "${FEATURES}/F5.npy" ]]; then
  echo ">>> F7 = standardized concat(F2, F5)"
  "${PYTHON}" "${REPO_DIR}/phase0/p0a/07_compute_f7.py" \
    --f2 "${FEATURES}/F2.npy" \
    --f5 "${FEATURES}/F5.npy" \
    --metadata "${META}" \
    --output "${FEATURES}/F7.npy"
else
  echo "ERROR: F5.npy missing — GPU extract incomplete" >&2
  exit 1
fi

echo ">>> feature manifest"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_write_feature_manifest.py" \
  --features-dir "${FEATURES}" \
  --metadata "${META}"

echo ">>> verify (require extended F3–F7)"
"${PYTHON}" "${REPO_DIR}/phase0/p0a/07_verify_moe_features.py" \
  --features-dir "${FEATURES}" \
  --routing-shards "${SHARDS}" \
  --routing-merged "${MERGED}" \
  --manifest "${FEATURES}/feature_manifest.json" \
  --expected-shards "${EXPECTED_SHARDS}" \
  --require-extended

echo "=== Phase 2 MoE merge done ==="
ls -lh "${FEATURES}"/F*.npy
echo "NEXT: compute cds_vectors (BC3) + F7_pca20 on development atlas, then gap retrieval"
