"""Locked Phase 2 coverage-aware annotator configuration.

Primary product gate: broad precision–coverage.
Family metrics are supporting sequence-family utility only.
"""

from __future__ import annotations

# Panel
N_DEVELOPMENT_GENOMES = 75
N_CONFIRMATION_GENOMES = 75
N_PANEL_GENOMES = N_DEVELOPMENT_GENOMES + N_CONFIRMATION_GENOMES
PANEL_SEED = 20260717

# Product endpoints
CONFIRMATORY_ENDPOINT = "broad"
SUPPORTING_ENDPOINT = "family"
PRIMARY_METRIC = "precision_coverage_broad"

# DIAMOND / gap
TOPK = 10
GAP_MIN_POSTMASK_NEIGHBORS = TOPK
# Development-locked defaults; calibration may tighten bitscore/coverage.
DEFAULT_MIN_BITSCORE = 50.0
DEFAULT_MIN_QUERY_COVER = 0.5

# Power floors → underpowered, not Fail/Pass
MIN_GAP_QUERIES_CONFIRM = 200
MIN_CONFIRM_GENOMES_WITH_GAP = 20

# MoE routing gap candidate: lock exactly one before confirmation.
# Audit may report both; confirmation uses LOCKED_MOE_GAP_VIEW only.
# Set to None until win/harm audit (or prereg) locks F7 or F7_pca20.
CANDIDATE_MOE_GAP_VIEWS: tuple[str, ...] = ("F7_pca20", "F7")
LOCKED_MOE_GAP_VIEW: str | None = None  # filled after audit tip/addendum
CONTROL_VIEW = "BC3_aa"

# GenomeOcean non-routing arm
GO_HIDDEN_POOLING = "strand_corrected_mean"
GO_HIDDEN_LAYER = "final_hidden"

# Protein-LM external reference (not a Pass gate)
PROTEIN_LM_NAME = "esm2_t33_650M_UR50D"
PROTEIN_LM_VERSION = "facebook/esm2_t33_650M_UR50D"
PROTEIN_LM_POOLING = "mean_aa"

# Precision floor for selective product (development-locked target)
TARGET_BROAD_PRECISION = 0.85
TARGET_BROAD_COVERAGE = 0.20

# Remote-identity supporting strata
REMOTE_IDENTITY_MAX = 0.35
REMOTE_COVERAGE_MIN = 0.50

# Product recommendation outcomes (decision must enumerate all)
PRODUCT_OUTCOMES: tuple[str, ...] = (
    "DIAMOND_only",
    "DIAMOND_BC3",
    "DIAMOND_MoE_BC3",
    "DIAMOND_GO_hidden",
    "DIAMOND_BC3_GO_hidden",
    "abstain_no_validated_annotator",
)

# Win/harm multi-metric consistent MoE win (predeclared)
MIN_GENOMES_WITH_MULTI_METRIC_MOE = 2
MIN_MULTI_METRIC_MOE_WINS = 50


def is_multi_metric_moe_win(
    moe_hit: float,
    bc3_hit: float,
    delta_precision: float,
    delta_mrr: float,
    delta_ndcg: float | None,
) -> bool:
    """MoE-only hit@10 AND Δprec>0 AND (ΔMRR>0 OR ΔnDCG>0)."""
    if not (moe_hit >= 0.5 and bc3_hit < 0.5):
        return False
    if delta_precision <= 0:
        return False
    ndcg_ok = delta_ndcg is not None and delta_ndcg > 0
    return delta_mrr > 0 or ndcg_ok


def lock_moe_gap_view(view: str) -> str:
    if view not in CANDIDATE_MOE_GAP_VIEWS:
        raise ValueError(f"MoE gap view must be one of {CANDIDATE_MOE_GAP_VIEWS}, got {view}")
    return view


# Outcomes that insert a learned method above BC3 on DIAMOND gaps
GAP_ARM_OUTCOMES: frozenset[str] = frozenset({
    "DIAMOND_MoE_BC3",
    "DIAMOND_GO_hidden",
    "DIAMOND_BC3_GO_hidden",
})
