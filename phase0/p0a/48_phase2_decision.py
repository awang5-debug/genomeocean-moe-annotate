#!/usr/bin/env python3
"""State-safe Phase 2 product decision synthesis.

Enumerates all product outcomes. Audit alone cannot lock DIAMOND→MoE→BC3.
Underpowered gap counts are never Fail/Pass.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.phase2_annotator_config import (  # noqa: E402
    PRODUCT_OUTCOMES,
    TARGET_BROAD_COVERAGE,
    TARGET_BROAD_PRECISION,
    GAP_ARM_OUTCOMES,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_decision")


def meets_broad_gate(method_block: dict, *, prec: float, cov: float) -> bool:
    broad = method_block.get("broad") or {}
    p, c = broad.get("precision"), broad.get("coverage")
    return (
        isinstance(p, (int, float)) and isinstance(c, (int, float))
        and p >= prec and c >= cov
    )


def gap_arm_ok(
    method_block: dict | None,
    outcome: str,
    *,
    require_ci: bool = False,
) -> bool:
    """MoE/GO outcomes require an explicit gap-vs-BC3 gate sidecar.

    When ``require_ci`` (confirmation role), ``ci_lo`` must be present and > 0.
    """
    if outcome not in GAP_ARM_OUTCOMES:
        return True
    if not method_block:
        return False
    gate = method_block.get("gap_gate") or {}
    if gate.get("beats_bc3") is not True:
        return False
    ci_lo = gate.get("ci_lo")
    if require_ci:
        if not isinstance(ci_lo, (int, float)) or ci_lo <= 0:
            return False
    elif ci_lo is not None and isinstance(ci_lo, (int, float)) and ci_lo <= 0:
        return False
    n_gap = gate.get("n_gap")
    n_genomes = gate.get("n_genomes")
    if n_gap is not None and isinstance(n_gap, (int, float)) and n_gap <= 0:
        return False
    if n_genomes is not None and isinstance(n_genomes, (int, float)) and n_genomes <= 0:
        return False
    return True


def decide(
    confirm: dict,
    *,
    moe_arm_authorized: bool,
    role: str = "confirmation",
) -> dict:
    power = confirm.get("power_status")
    if power == "underpowered":
        return {
            "status": "underpowered",
            "product_recommendation": None,
            "rationale": (
                "Gap-query or genomes-with-gap floors not met; "
                "not Fail and not Pass."
            ),
        }
    if not confirm.get("methods"):
        return {
            "status": "incomplete",
            "product_recommendation": None,
            "rationale": "Missing confirmation method summaries.",
        }

    methods = confirm["methods"]
    prec = confirm.get("target_broad_precision", TARGET_BROAD_PRECISION)
    cov = confirm.get("target_broad_coverage", TARGET_BROAD_COVERAGE)
    require_ci = role == "confirmation"

    # Each named method is a full stack policy evaluated on the common pool.
    # Gap-subset tags (MoE_gap, BC3_aa, GO_hidden) are NOT product outcomes —
    # require literally named DIAMOND_* stack methods for decision Pass.
    candidates: list[tuple[str, dict | None, bool]] = [
        ("DIAMOND_MoE_BC3", methods.get("DIAMOND_MoE_BC3"),
         moe_arm_authorized),
        ("DIAMOND_BC3_GO_hidden", methods.get("DIAMOND_BC3_GO_hidden"), True),
        ("DIAMOND_BC3", methods.get("DIAMOND_BC3"), True),
        ("DIAMOND_GO_hidden", methods.get("DIAMOND_GO_hidden"), True),
        ("DIAMOND_only", methods.get("DIAMOND") or methods.get("DIAMOND_blastp")
         or methods.get("DIAMOND_only"), True),
    ]
    for outcome, block, allowed in candidates:
        if not allowed or not block:
            continue
        if not meets_broad_gate(block, prec=prec, cov=cov):
            continue
        if not gap_arm_ok(block, outcome, require_ci=require_ci):
            continue
        notes = {
            "DIAMOND_MoE_BC3": (
                "Confirmation Pass for DIAMOND→MoE→BC3 on sealed panel "
                "(audit-authorized arm + tip; broad gate + gap-vs-BC3 met)."
            ),
            "DIAMOND_BC3_GO_hidden": (
                "DIAMOND→BC3→GO-hidden meets broad gate and gap-vs-BC3 on confirmation."
            ),
            "DIAMOND_BC3": "DIAMOND→BC3 meets broad precision–coverage gate.",
            "DIAMOND_GO_hidden": (
                "GO-hidden gap arm meets broad gate and gap-vs-BC3 with DIAMOND first."
            ),
            "DIAMOND_only": (
                "DIAMOND selective calls meet broad gate; fallbacks not needed."
            ),
        }
        return {
            "status": "pass",
            "product_recommendation": outcome,
            "rationale": notes[outcome],
        }

    return {
        "status": "fail",
        "product_recommendation": "abstain_no_validated_annotator",
        "rationale": (
            "No stack met the confirmatory broad precision–coverage gate "
            "(and gap-vs-BC3 where required) on the sealed confirmation panel."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--confirmation-json", type=Path, required=True)
    p.add_argument("--development-json", type=Path, default=None)
    p.add_argument("--win-harm-json", type=Path, default=None)
    p.add_argument("--require-moe-arm-tip", action="store_true",
                   help="Require science_lead_tip date before MoE-before-BC3 Pass")
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/phase2_coverage_decision.md"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.confirmation_json.is_file():
        LOG.error("missing %s", args.confirmation_json)
        return 1
    confirm = json.loads(args.confirmation_json.read_text())

    moe_authorized = False
    win_harm = None
    if args.win_harm_json and args.win_harm_json.is_file():
        win_harm = json.loads(args.win_harm_json.read_text())
        decision = win_harm.get("decision") or {}
        tip = win_harm.get("science_lead_tip") or {}
        tipped = bool(tip.get("date") and tip.get("initials"))
        if decision.get("confirmation_arm") == "DIAMOND_MoE_BC3":
            if args.require_moe_arm_tip and not tipped:
                LOG.warning(
                    "MoE-before-BC3 arm hypothesized but science-lead tip missing; "
                    "treating as unauthorized for product Pass"
                )
            else:
                moe_authorized = tipped or not args.require_moe_arm_tip

    result = decide(
        confirm,
        moe_arm_authorized=moe_authorized,
        role=confirm.get("role", "confirmation"),
    )
    payload = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "confirmation_power_status": confirm.get("power_status"),
        "moe_arm_authorized": moe_authorized,
        "product_outcomes_enumerated": list(PRODUCT_OUTCOMES),
        **result,
        "notes": (
            "Win/harm audit cannot lock DIAMOND→MoE→BC3 as product stack. "
            "Sealed-panel confirmation Pass required for deployment wording."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".json").write_text(json.dumps(payload, indent=2) + "\n")
    lines = [
        "# Phase 2 coverage-aware decision",
        "",
        f"**status:** `{result['status']}`",
        f"**product_recommendation:** `{result['product_recommendation']}`",
        f"**moe_arm_authorized:** `{moe_authorized}`",
        "",
        result["rationale"],
        "",
        "Enumerated outcomes: " + ", ".join(f"`{x}`" for x in PRODUCT_OUTCOMES),
        "",
    ]
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s status=%s", args.output, result["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
