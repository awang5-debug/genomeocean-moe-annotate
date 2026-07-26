#!/usr/bin/env python3
"""Lock GenomeOcean final-hidden + protein-LM external-reference specs for Phase 2.

Writes a development lock file. Protein-LM cannot promote/demote Pass/Fail.
Extraction itself is deferred to cluster GPU jobs; this script only freezes
name/version/pooling so confirmation cannot drift.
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
    GO_HIDDEN_LAYER,
    GO_HIDDEN_POOLING,
    LOCKED_MOE_GAP_VIEW,
    PROTEIN_LM_NAME,
    PROTEIN_LM_POOLING,
    PROTEIN_LM_VERSION,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("lock_hidden_arm")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--moe-view", default=LOCKED_MOE_GAP_VIEW,
        help="Optional locked MoE gap view id (None if no MoE-before-BC3 arm)",
    )
    p.add_argument(
        "--output", type=Path,
        default=Path("phase0/calibration/phase2_hidden_representation_lock.json"),
    )
    p.add_argument(
        "--force", action="store_true",
        help="Overwrite an existing lock (development only; never on confirmation)",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.output.is_file() and not args.force:
        existing = json.loads(args.output.read_text())
        LOG.info("lock already present at %s; use --force to overwrite", args.output)
        print(json.dumps(existing, indent=2))
        return 0

    payload = {
        "schema_version": "phase2.0",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "go_hidden": {
            "layer": GO_HIDDEN_LAYER,
            "pooling": GO_HIDDEN_POOLING,
            "role": "orthogonal_gap_arm",
            "extraction_status": "pending_gpu_job",
        },
        "protein_lm": {
            "name": PROTEIN_LM_NAME,
            "version": PROTEIN_LM_VERSION,
            "pooling": PROTEIN_LM_POOLING,
            "role": "external_reference_only",
            "can_promote_or_demote_pass_fail": False,
            "extraction_status": "pending_gpu_job",
        },
        "locked_moe_gap_view": args.moe_view,
        "notes": (
            "Freeze before confirmation. Protein-LM is labeled external reference "
            "only. GO-hidden uses strand-corrected mean pool of final hidden state."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    LOG.info("wrote %s", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
