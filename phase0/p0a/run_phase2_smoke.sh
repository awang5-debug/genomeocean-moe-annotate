#!/usr/bin/env bash
# Local smoke tests for Phase 2 scripts on tiny synthetic fixtures.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO}"
if [ -z "${PYTHON:-}" ]; then
  for _py in python3.11 python3.10 python3.9 python3; do
    if command -v "${_py}" >/dev/null 2>&1; then
      PYTHON="${_py}"
      break
    fi
  done
fi
PYTHON="${PYTHON:?need python3.9+}"
SMOKE="$(mktemp -d "${TMPDIR:-/tmp}/phase2_smoke.XXXXXX")"
trap 'rm -rf "${SMOKE}"' EXIT

echo "=== Phase 2 smoke dir: ${SMOKE} (python=${PYTHON}) ==="

# --- Panel ---
{
  echo -e "genome_id\tgenus\ttaxonomic_group\tassembly_quality\tgenome_size_bp"
  for i in $(seq 0 159); do
    g=$((i % 2))
    echo -e "g${i}\tGenus${i}\tTG${g}\tcomplete\t$((1000000 + i))"
  done
} > "${SMOKE}/candidates.tsv"

"${PYTHON}" phase0/p0a/44_build_phase2_panel.py \
  --candidates "${SMOKE}/candidates.tsv" \
  --output "${SMOKE}/panel.tsv" \
  --sidecar "${SMOKE}/panel.provenance.json"
test "$(${PYTHON} -c "import csv; print(sum(1 for _ in csv.DictReader(open('${SMOKE}/panel.tsv'), delimiter=chr(9))))")" = "150"

# --- DIAMOND coverage ---
{
  echo -e "query_cds_id\tn_raw_hits\tn_postmask_neighbors\tn_excluded\tgenome_id\ttop_bitscore\tquery_cover"
  echo -e "q0\t0\t0\t0\tg0\t\t"
  echo -e "q1\t20\t10\t5\tg1\t120\t0.9"
  echo -e "q2\t20\t3\t12\tg2\t80\t0.7"
  echo -e "q3\t4\t2\t0\tg3\t40\t0.4"
  echo -e "q4\t1000\t2\t5\tg4\t60\t0.6"
} > "${SMOKE}/diamond_pq.tsv"
"${PYTHON}" phase0/p0a/45_diamond_coverage_diagnostics.py \
  --diamond-per-query "${SMOKE}/diamond_pq.tsv" \
  --output "${SMOKE}/diamond_cov.md"

# --- Calibration ---
{
  echo -e "cds_id\ttrue_broad_label\tpredicted_broad_label\tconfidence_score"
  for i in $(seq 0 99); do
    if [ "$i" -lt 40 ]; then score=0.95; else score=0.40; fi
    if [ "$i" -lt 38 ] || { [ "$i" -ge 40 ] && [ "$i" -lt 50 ]; }; then pred=enzyme; else pred=other; fi
    echo -e "c${i}\tenzyme\t${pred}\t${score}"
  done
} > "${SMOKE}/dev_pred.tsv"
"${PYTHON}" phase0/p0a/46_calibrate_selective_annotator.py \
  --development-predictions "${SMOKE}/dev_pred.tsv" \
  --diamond-per-query "${SMOKE}/diamond_pq.tsv" \
  --output "${SMOKE}/cal.json"
test -f "${SMOKE}/cal.json"
CAL_SHA="$("${PYTHON}" -c "import hashlib; print(hashlib.sha256(open('${SMOKE}/cal.json','rb').read()).hexdigest())")"
THR="$("${PYTHON}" -c "import json; print(f\"{float(json.load(open('${SMOKE}/cal.json'))['fit']['threshold']):.6f}\")")"

# --- Evaluate + decision ---
{
  echo -e "method\tquery_cds_id\tgenome_id\tis_gap\ttrue_broad_label\tpredicted_broad_label\tabstain\ttrue_family_label\tpredicted_family_label\tmax_atlas_identity\tmax_atlas_coverage\tcalibration_sha256\tthreshold_applied"
  for method in DIAMOND DIAMOND_BC3; do
    for i in $(seq 0 9); do
      echo -e "${method}\tq${i}\tg${i}\t1\tenzyme\tenzyme\tFalse\t\t\t0.2\t0.9\t${CAL_SHA}\t${THR}"
    done
  done
} > "${SMOKE}/confirm_pred.tsv"
"${PYTHON}" phase0/p0a/47_evaluate_phase2_annotator.py \
  --predictions "${SMOKE}/confirm_pred.tsv" \
  --calibration "${SMOKE}/cal.json" \
  --role confirmation \
  --output "${SMOKE}/confirm.md"
# underpowered (10 << 200)
"${PYTHON}" -c "import json; d=json.load(open('${SMOKE}/confirm.json')); assert d['power_status']=='underpowered'"

"${PYTHON}" phase0/p0a/48_phase2_decision.py \
  --confirmation-json "${SMOKE}/confirm.json" \
  --output "${SMOKE}/decision.md"
"${PYTHON}" -c "import json; d=json.load(open('${SMOKE}/decision.json')); assert d['status']=='underpowered'"

# Powered Pass path
"${PYTHON}" -c "
import json
from pathlib import Path
smoke = Path('${SMOKE}')
payload = {
    'power_status': 'powered',
    'target_broad_precision': 0.85,
    'target_broad_coverage': 0.20,
    'methods': {
        'DIAMOND': {'broad': {'precision': 0.9, 'coverage': 0.1}},
        'DIAMOND_BC3': {'broad': {'precision': 0.88, 'coverage': 0.35}},
    },
}
(smoke / 'confirm_powered.json').write_text(json.dumps(payload))
"
"${PYTHON}" phase0/p0a/48_phase2_decision.py \
  --confirmation-json "${SMOKE}/confirm_powered.json" \
  --output "${SMOKE}/decision_powered.md"
"${PYTHON}" -c "import json; d=json.load(open('${SMOKE}/decision_powered.json')); assert d['product_recommendation']=='DIAMOND_BC3'"

# --- Win/harm on synthetic per-query ---
{
  echo -e "query_cds_id\tfeature_view\tidentity_setting\tlabel_field\tsplit_policy\tscored\thit_at_10\tprecision_at_10\trr_first_hit\tndcg_at_10\tcode_commit\tpanel_fingerprint_sha256\tquery_label"
  for view in F7_pca20 BC3_aa; do
    for i in $(seq 0 59); do
      g=$((i % 3))
      if [ "$view" = "F7_pca20" ]; then
        # MoE hits first 25 across genomes 0,1
        if [ "$i" -lt 25 ]; then hit=1; prec=0.6; mrr=0.5; ndcg=0.5; else hit=0; prec=0.1; mrr=0.0; ndcg=0.0; fi
      else
        # BC3 hits middle band
        if [ "$i" -ge 20 ] && [ "$i" -lt 45 ]; then hit=1; prec=0.55; mrr=0.4; ndcg=0.4; else hit=0; prec=0.05; mrr=0.0; ndcg=0.0; fi
      fi
      echo -e "q${i}\t${view}\thard\tbroad\tleave_genus\t1\t${hit}\t${prec}\t${mrr}\t${ndcg}\tcommitX\tpanelY\tenzyme"
    done
  done
} > "${SMOKE}/g1_broad.tsv"
{
  echo -e "cds_id\tgenome_id\tgenus\tbroad_label\tgc_content\tnt_length"
  for i in $(seq 0 59); do
    echo -e "q${i}\tg$((i % 3))\tGenus$((i % 3))\tenzyme\t0.5\t900"
  done
} > "${SMOKE}/meta.tsv"
mkdir -p "${SMOKE}/phase0/retrieval" "${SMOKE}/phase0/reports"
# Minimal fake required artifacts for manifest
for rel in \
  phase0/retrieval/geometry_g1_broad_per_query.tsv \
  phase0/retrieval/geometry_g1_family_per_query.tsv \
  phase0/retrieval/geometry_g1_broad_per_query_atlas_ids.tsv \
  phase0/retrieval/geometry_g1_family_per_query_atlas_ids.tsv
do
  cp "${SMOKE}/g1_broad.tsv" "${SMOKE}/${rel}"
done
echo '{"code_commit":"commitX","panel_fingerprint_sha256":"panelY"}' \
  > "${SMOKE}/phase0/reports/geometry_retrieval_summary.json"
echo '{}' > "${SMOKE}/phase0/reports/probe_beyond_bc3.json"
echo '{}' > "${SMOKE}/phase0/reports/diamond_family_ceiling.json"

"${PYTHON}" phase0/p0a/51_phase1c_artifact_manifest.py \
  --repo "${SMOKE}" \
  --output "${SMOKE}/manifest.json"
"${PYTHON}" -c "import json; assert json.load(open('${SMOKE}/manifest.json'))['audit_ready']"

"${PYTHON}" phase0/p0a/49_moe_win_harm_audit.py \
  --broad-per-query "${SMOKE}/g1_broad.tsv" \
  --metadata "${SMOKE}/meta.tsv" \
  --g1-json "${SMOKE}/phase0/reports/geometry_retrieval_summary.json" \
  --artifact-manifest "${SMOKE}/manifest.json" \
  --output "${SMOKE}/win_harm.md"
test -f "${SMOKE}/moe_win_harm_joined_per_query.tsv"

"${PYTHON}" phase0/p0a/50_moe_win_case_studies.py \
  --joined "${SMOKE}/moe_win_harm_joined_per_query.tsv" \
  --max-cases 10 \
  --output "${SMOKE}/cases.md"

"${PYTHON}" phase0/p0a/52_lock_hidden_representation_arm.py \
  --output "${SMOKE}/hidden_lock.json" \
  --moe-view F7_pca20

# --- Pytest subset ---
if "${PYTHON}" -c "import pytest" 2>/dev/null; then
  echo "=== pytest phase2 ==="
  "${PYTHON}" -m pytest phase0/tests/test_phase2_coverage_annotator.py -q --tb=short
else
  echo "pytest not installed; skipping unit suite (smoke scripts OK)"
fi

echo "=== Phase 2 smoke OK ==="
