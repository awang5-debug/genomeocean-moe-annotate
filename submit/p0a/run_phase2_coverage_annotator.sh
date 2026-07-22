#!/bin/bash
#SBATCH --job-name=p0a_phase2
#SBATCH --account=pc_jgiga
#SBATCH --partition=lr7
#SBATCH --qos=lr_normal
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH --output=phase0/logs/p0a_phase2_coverage_%j.out
#SBATCH --error=phase0/logs/p0a_phase2_coverage_%j.err

# Phase 2 coverage-aware annotator stages.
# Example:
#   PHASE2_STAGES=hygiene,win-harm sbatch submit/p0a/run_phase2_coverage_annotator.sh
# Core: hygiene,win-harm,panel,diamond-diag,calibrate,bind-dev,bind-confirm,
#       stitch-bc3,hidden-lock,lock-moe-view,evaluate-dev,evaluate-confirm,
#       attach-gap-gate,decision,seal-bc3
# Optional after tipped MoE addendum: moe-gap-dev,moe-gap-confirm
# Heavy extraction (GPU / DIAMOND jobs): diamond-dev,diamond-confirm,hidden-dev,
#   proteinlm-ref,hidden-confirm — use dedicated submit scripts:
#   submit/p0a/run_phase2_diamond_dev.sh
#   submit/p0a/run_phase2_diamond_confirm.sh
# Workstream B seal (preferred one-shot):
#   submit/p0a/run_diamond_bc3_confirm_seal.sh
# Wire prediction TSVs via env vars below for calibrate/bind/evaluate stages.
# Typical DIAMOND-dev follow-on:
#   PHASE2_STAGES=calibrate,bind-dev,evaluate-dev
#   PHASE2_DEV_PREDICTIONS=phase0/diamond_phase2/dev/diamond_predictions.tsv
#   PHASE2_DIAMOND_PER_QUERY=phase0/diamond_phase2/dev/diamond_per_query.tsv
# Typical DIAMOND-confirm follow-on (no retune):
#   PHASE2_STAGES=bind-confirm,evaluate-confirm
#   PHASE2_CONFIRM_PREDICTIONS=phase0/diamond_phase2/confirm/diamond_predictions.tsv
# Typical DIAMOND_BC3 Workstream B package:
#   PHASE2_STAGES=bind-confirm,stitch-bc3,evaluate-confirm,decision,seal-bc3
#   PHASE2_CONFIRM_PREDICTIONS=phase0/diamond_phase2/confirm/diamond_predictions.tsv
#   PHASE2_BC3_GAP_PREDICTIONS=phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv

set -euo pipefail

if [ -n "${SLURM_SUBMIT_DIR:-}" ] && [ -d "${SLURM_SUBMIT_DIR}/phase0" ]; then
    REPO_DIR="${SLURM_SUBMIT_DIR}"
else
    REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
fi
cd "${REPO_DIR}"
source "${REPO_DIR}/phase0/p0a/env.sh"

REQUESTED_STAGES="${PHASE2_STAGES:-hygiene}"
STAGES=",${REQUESTED_STAGES},"
has_stage() { [[ "${STAGES}" == *",$1,"* ]]; }
require_file() { [ -f "$1" ] || { echo "ERROR: missing $1" >&2; exit 1; }; }

mkdir -p phase0/logs phase0/reports phase0/calibration phase0/data

echo "=== Phase 2 stages: ${REQUESTED_STAGES} ==="
echo "code_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"

if has_stage hygiene; then
    echo "=== hygiene: durable Phase 1C artifact manifest ==="
    LRC_ARGS=()
    if [ -n "${PHASE1C_LRC_REPO:-}" ]; then
        LRC_ARGS=(--lrc-repo "${PHASE1C_LRC_REPO}" --copy-missing)
    fi
    "${PYTHON}" phase0/p0a/51_phase1c_artifact_manifest.py "${LRC_ARGS[@]}" \
        || echo "WARN: hygiene incomplete (audit_ready may be false); win-harm will refuse"
fi

if has_stage win-harm; then
    echo "=== win-harm: MoE vs BC3 exploratory audit ==="
    MANIFEST=phase0/reports/phase1c_durable_artifact_manifest.json
    require_file "${MANIFEST}"
    "${PYTHON}" phase0/p0a/49_moe_win_harm_audit.py \
        --broad-per-query phase0/retrieval/geometry_g1_broad_per_query.tsv \
        --family-per-query phase0/retrieval/geometry_g1_family_per_query.tsv \
        --metadata phase0/cds/cds_metadata.tsv \
        --g1-json phase0/reports/geometry_retrieval_summary.json \
        --artifact-manifest "${MANIFEST}" \
        --output phase0/reports/moe_win_harm_audit.md
    if [ -f phase0/reports/moe_win_harm_joined_per_query.tsv ]; then
        "${PYTHON}" phase0/p0a/50_moe_win_case_studies.py \
            --joined phase0/reports/moe_win_harm_joined_per_query.tsv \
            --output phase0/reports/moe_win_case_studies.md || true
    fi
fi

if has_stage panel; then
    echo "=== panel: freeze 75/75 roles from candidates TSV ==="
    CAND="${PHASE2_CANDIDATES:-phase0/data/phase2_candidate_genomes.tsv}"
    require_file "${CAND}"
    META_ARGS=()
    if [ -f phase0/cds/cds_metadata.tsv ] && [ -f phase0/labels/family_labels_hmmer.tsv ]; then
        META_ARGS=(--metadata phase0/cds/cds_metadata.tsv \
            --family-labels phase0/labels/family_labels_hmmer.tsv)
    fi
    "${PYTHON}" phase0/p0a/44_build_phase2_panel.py \
        --candidates "${CAND}" \
        --output phase0/data/phase2_panel_genomes.tsv \
        "${META_ARGS[@]}"
fi

if has_stage diamond-diag; then
    echo "=== diamond-diag: coverage shortfall classes ==="
    DQ="${PHASE2_DIAMOND_PER_QUERY:?set PHASE2_DIAMOND_PER_QUERY}"
    require_file "${DQ}"
    "${PYTHON}" phase0/p0a/45_diamond_coverage_diagnostics.py \
        --diamond-per-query "${DQ}" \
        --metadata phase0/cds/cds_metadata.tsv \
        --output phase0/reports/diamond_coverage_diagnostics.md
fi

if has_stage calibrate; then
    echo "=== calibrate: development selective thresholds ==="
    PRED="${PHASE2_DEV_PREDICTIONS:?set PHASE2_DEV_PREDICTIONS}"
    require_file "${PRED}"
    DQ_ARGS=()
    if [ -n "${PHASE2_DIAMOND_PER_QUERY:-}" ] && [ -f "${PHASE2_DIAMOND_PER_QUERY}" ]; then
        DQ_ARGS=(--diamond-per-query "${PHASE2_DIAMOND_PER_QUERY}")
    fi
    "${PYTHON}" phase0/p0a/46_calibrate_selective_annotator.py \
        --development-predictions "${PRED}" \
        "${DQ_ARGS[@]}" \
        --output phase0/calibration/phase2_selective_calibration.json
fi

if has_stage bind-dev; then
    echo "=== bind-dev: stamp calibration + apply threshold on development predictions ==="
    PRED="${PHASE2_DEV_PREDICTIONS:?set PHASE2_DEV_PREDICTIONS}"
    require_file "${PRED}"
    require_file phase0/calibration/phase2_selective_calibration.json
    BOUND="${PHASE2_BOUND_PREDICTIONS:-phase0/diamond_phase2/dev/diamond_predictions_bound.tsv}"
    "${PYTHON}" phase0/p0a/58_bind_selective_calibration.py \
        --predictions "${PRED}" \
        --calibration phase0/calibration/phase2_selective_calibration.json \
        --output "${BOUND}"
    export PHASE2_BOUND_PREDICTIONS="${BOUND}"
fi

if has_stage bind-confirm; then
    echo "=== bind-confirm: stamp locked development calibration on confirmation predictions ==="
    PRED="${PHASE2_CONFIRM_PREDICTIONS:?set PHASE2_CONFIRM_PREDICTIONS}"
    require_file "${PRED}"
    require_file phase0/calibration/phase2_selective_calibration.json
    BOUND="${PHASE2_BOUND_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions_bound.tsv}"
    "${PYTHON}" phase0/p0a/58_bind_selective_calibration.py \
        --predictions "${PRED}" \
        --calibration phase0/calibration/phase2_selective_calibration.json \
        --output "${BOUND}"
    export PHASE2_BOUND_CONFIRM_PREDICTIONS="${BOUND}"
fi

if has_stage stitch-bc3; then
    echo "=== stitch-bc3: literal DIAMOND_BC3 stack (Workstream B) ==="
    BOUND="${PHASE2_BOUND_CONFIRM_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_predictions_bound.tsv}"
    BC3="${PHASE2_BC3_GAP_PREDICTIONS:-phase0/retrieval_phase2/gap_confirm/BC3_aa_predictions.tsv}"
    STACK="${PHASE2_STACK_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_bc3_stack_predictions.tsv}"
    require_file "${BOUND}"
    require_file "${BC3}"
    "${PYTHON}" phase0/p0a/65_stitch_diamond_bc3.py \
        --diamond-predictions "${BOUND}" \
        --bc3-gap-predictions "${BC3}" \
        --output "${STACK}"
    export PHASE2_BOUND_CONFIRM_PREDICTIONS="${STACK}"
    export PHASE2_CONFIRM_PREDICTIONS="${STACK}"
fi

if has_stage hidden-lock; then
    echo "=== hidden-lock: freeze GO-hidden + protein-LM specs ==="
    MOE_VIEW_ARGS=()
    if [ -n "${PHASE2_LOCKED_MOE_VIEW:-}" ]; then
        MOE_VIEW_ARGS=(--moe-view "${PHASE2_LOCKED_MOE_VIEW}")
    fi
    "${PYTHON}" phase0/p0a/52_lock_hidden_representation_arm.py \
        --output phase0/calibration/phase2_hidden_representation_lock.json \
        "${MOE_VIEW_ARGS[@]}"
fi

if has_stage lock-moe-view; then
    echo "=== lock-moe-view: tipped audit → locked MoE gap view ==="
    require_file phase0/reports/moe_win_harm_audit.json
    "${PYTHON}" phase0/p0a/53_lock_moe_gap_view.py \
        --win-harm-json phase0/reports/moe_win_harm_audit.json \
        --output phase0/calibration/phase2_moe_gap_view_lock.json
fi

if has_stage moe-gap-dev || has_stage moe-gap-confirm; then
    echo "=== moe-gap-*: confirmation arm stages ==="
    WH=phase0/reports/moe_win_harm_audit.json
    require_file "${WH}"
    require_file phase0/calibration/phase2_moe_gap_view_lock.json
    "${PYTHON}" - <<'PY'
import json, sys
wh = json.load(open("phase0/reports/moe_win_harm_audit.json"))
tip = wh.get("science_lead_tip") or {}
arm = (wh.get("decision") or {}).get("confirmation_arm")
lock = json.load(open("phase0/calibration/phase2_moe_gap_view_lock.json"))
if arm != "DIAMOND_MoE_BC3":
    print("ERROR: moe-gap stages require confirmation_arm=DIAMOND_MoE_BC3", file=sys.stderr)
    sys.exit(1)
if not (tip.get("date") and tip.get("initials")):
    print(
        "ERROR: science-lead tip/date required on win/harm before moe-gap stages",
        file=sys.stderr,
    )
    sys.exit(1)
print(
    "moe-gap tip gate OK; locked_moe_view=",
    lock.get("locked_moe_gap_view"),
)
PY
    echo "NOTE: run retrieval for locked MoE view on DIAMOND-gap queries;"
    echo "      set PHASE2_DEV_PREDICTIONS / PHASE2_CONFIRM_PREDICTIONS with method=DIAMOND_MoE_BC3"
fi

if has_stage attach-gap-gate; then
    echo "=== attach-gap-gate: MoE/GO vs BC3 on formal gaps ==="
    EVAL_JSON="${PHASE2_EVAL_JSON:?set PHASE2_EVAL_JSON (47 output .json)}"
    PRED="${PHASE2_GAP_PREDICTIONS:-${PHASE2_CONFIRM_PREDICTIONS:-${PHASE2_DEV_PREDICTIONS:-}}}"
    if [ -z "${PRED}" ]; then
        echo "ERROR: set PHASE2_GAP_PREDICTIONS or CONFIRM/DEV predictions" >&2
        exit 1
    fi
    require_file "${EVAL_JSON}"
    require_file "${PRED}"
    "${PYTHON}" phase0/p0a/54_attach_gap_gate.py \
        --eval-json "${EVAL_JSON}" \
        --predictions "${PRED}"
fi

if has_stage evaluate-dev; then
    PRED="${PHASE2_BOUND_PREDICTIONS:-}"
    if [ -z "${PRED}" ]; then
        PRED="${PHASE2_DEV_PREDICTIONS:?set PHASE2_BOUND_PREDICTIONS or PHASE2_DEV_PREDICTIONS}"
    fi
    require_file "${PRED}"
    require_file phase0/calibration/phase2_selective_calibration.json
    "${PYTHON}" phase0/p0a/47_evaluate_phase2_annotator.py \
        --predictions "${PRED}" \
        --calibration phase0/calibration/phase2_selective_calibration.json \
        --role development \
        --output phase0/reports/phase2_coverage_annotator_development.md
fi

if has_stage evaluate-confirm; then
    PRED="${PHASE2_BOUND_CONFIRM_PREDICTIONS:-}"
    if [ -z "${PRED}" ]; then
        PRED="${PHASE2_CONFIRM_PREDICTIONS:?set PHASE2_BOUND_CONFIRM_PREDICTIONS or PHASE2_CONFIRM_PREDICTIONS}"
    fi
    require_file "${PRED}"
    require_file phase0/calibration/phase2_selective_calibration.json
    "${PYTHON}" phase0/p0a/47_evaluate_phase2_annotator.py \
        --predictions "${PRED}" \
        --calibration phase0/calibration/phase2_selective_calibration.json \
        --role confirmation \
        --output phase0/reports/phase2_coverage_annotator_confirmation.md
fi

if has_stage decision; then
    require_file phase0/reports/phase2_coverage_annotator_confirmation.json
    WH_ARGS=()
    # MoE tip gate only when MoE stack methods are present (not Workstream B alone).
    if [ -f phase0/reports/moe_win_harm_audit.json ] && \
       grep -q '"DIAMOND_MoE_BC3"' phase0/reports/phase2_coverage_annotator_confirmation.json 2>/dev/null; then
        WH_ARGS=(--win-harm-json phase0/reports/moe_win_harm_audit.json --require-moe-arm-tip)
    fi
    "${PYTHON}" phase0/p0a/48_phase2_decision.py \
        --confirmation-json phase0/reports/phase2_coverage_annotator_confirmation.json \
        "${WH_ARGS[@]}" \
        --output phase0/reports/phase2_coverage_decision.md
fi

if has_stage seal-bc3; then
    echo "=== seal-bc3: Workstream B confirmation package ==="
    require_file phase0/reports/phase2_coverage_annotator_confirmation.json
    require_file phase0/reports/phase2_coverage_decision.json
    STACK_TSV="${PHASE2_STACK_PREDICTIONS:-phase0/diamond_phase2/confirm/diamond_bc3_stack_predictions.tsv}"
    STITCH_PROV="${STACK_TSV%.tsv}.provenance.json"
    PROV_ARGS=()
    if [ -f "${STITCH_PROV}" ]; then
        PROV_ARGS=(--stitch-provenance "${STITCH_PROV}")
    fi
    STACK_ARGS=()
    if [ -f "${STACK_TSV}" ]; then
        STACK_ARGS=(--stack-predictions "${STACK_TSV}")
    fi
    "${PYTHON}" phase0/p0a/66_seal_diamond_bc3_confirm.py \
        --confirmation-json phase0/reports/phase2_coverage_annotator_confirmation.json \
        --decision-json phase0/reports/phase2_coverage_decision.json \
        "${PROV_ARGS[@]}" \
        "${STACK_ARGS[@]}" \
        --output phase0/reports/phase2_diamond_bc3_confirm.md \
        --team-reviews-copy team_reviews/artifacts/phase2_diamond_bc3_confirm.md
fi

echo "Phase 2 requested stages complete: ${REQUESTED_STAGES}"
