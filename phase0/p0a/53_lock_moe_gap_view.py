#!/usr/bin/env python3
"""Persist LOCKED_MOE_GAP_VIEW from a tipped win/harm audit only.

Refuses bare ``--view`` without a tipped audit JSON. Optional ``--view`` may
only confirm the audit's locked_moe_view. An explicit ``--override-reason``
plus tip fields is required to bypass a missing/untipped audit (emergency).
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
    CANDIDATE_MOE_GAP_VIEWS,
    lock_moe_gap_view,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("lock_moe_gap_view")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--win-harm-json", type=Path,
        default=Path("phase0/reports/moe_win_harm_audit.json"),
    )
    p.add_argument(
        "--view", default=None,
        help="Optional; must match tipped audit locked_moe_view (cannot lock alone)",
    )
    p.add_argument(
        "--override-reason", default=None,
        help="Required with --override-tip-initials/date if audit missing or untipped",
    )
    p.add_argument("--override-tip-initials", default=None)
    p.add_argument("--override-tip-date", default=None)
    p.add_argument(
        "--output", type=Path,
        default=Path("phase0/calibration/phase2_moe_gap_view_lock.json"),
    )
    p.add_argument("--force", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.output.is_file() and not args.force:
        LOG.info("lock already present at %s", args.output)
        return 0

    override = bool(
        args.override_reason and args.override_tip_initials and args.override_tip_date
    )
    if args.override_reason and not override:
        LOG.error(
            "--override-reason requires --override-tip-initials and --override-tip-date"
        )
        return 1

    view = args.view
    tip_ok = False
    arm = None
    wh_sha = None
    used_override = False

    if args.win_harm_json.is_file():
        wh = json.loads(args.win_harm_json.read_text())
        wh_sha = file_sha256(args.win_harm_json)
        decision = wh.get("decision") or {}
        tip = wh.get("science_lead_tip") or {}
        arm = decision.get("confirmation_arm")
        tip_ok = bool(tip.get("date") and tip.get("initials"))
        audit_view = decision.get("locked_moe_view")
        if arm != "DIAMOND_MoE_BC3":
            LOG.error(
                "win/harm confirmation_arm=%s; refusing MoE gap lock", arm,
            )
            return 1
        if not tip_ok and not override:
            LOG.error(
                "science-lead tip/date required on win/harm before locking MoE "
                "gap view (or pass dated --override-reason + tip fields)"
            )
            return 1
        if not tip_ok and override:
            tip_ok = True
            used_override = True
            LOG.warning("using override tip: %s", args.override_reason)
        if view and audit_view and view != audit_view:
            LOG.error("explicit --view %s != audit locked_moe_view %s", view, audit_view)
            return 1
        view = view or audit_view
        if not view:
            LOG.error("audit has no locked_moe_view and --view not set")
            return 1
    else:
        # Bare --view must never lock; require tipped override package.
        if not override:
            LOG.error(
                "missing %s; refuse bare --view. Provide tipped win/harm JSON "
                "or --override-reason with --override-tip-initials/date",
                args.win_harm_json,
            )
            return 1
        if not view:
            LOG.error("override path requires --view")
            return 1
        tip_ok = True
        used_override = True
        arm = "DIAMOND_MoE_BC3"
        LOG.warning(
            "locking MoE view without win/harm file via override: %s",
            args.override_reason,
        )

    if view not in CANDIDATE_MOE_GAP_VIEWS:
        LOG.error("view must be one of %s", CANDIDATE_MOE_GAP_VIEWS)
        return 1
    locked = lock_moe_gap_view(view)
    payload = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "locked_moe_gap_view": locked,
        "confirmation_arm": arm or "DIAMOND_MoE_BC3",
        "science_lead_tip_required": True,
        "science_lead_tip_present": tip_ok,
        "used_override": used_override,
        "override_reason": args.override_reason if used_override else None,
        "win_harm_sha256": wh_sha,
        "notes": (
            "Confirmation arm hypothesis only until sealed-panel Pass. "
            "Do not switch view after seeing confirmation results."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    LOG.info("wrote %s locked_moe_gap_view=%s", args.output, locked)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
