#!/usr/bin/env python3
"""Build Phase 2 retrieval atlas member list from panel roles + CDS metadata.

Writes one cds_id per line for eligible development (or confirmation) genomes
with evaluable broad labels. Used as --atlas-members for PCA fit and retrieval.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_atlas")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--panel", type=Path, required=True)
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument(
        "--role", choices=("development", "confirmation"), default="development",
        help="Which phase2_role genomes contribute atlas members (default development).",
    )
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.panel, args.metadata):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    genomes = {
        r["genome_id"]
        for r in csv.DictReader(open(args.panel), delimiter="\t")
        if r.get("phase2_role") == args.role
    }
    if not genomes:
        LOG.error("no panel genomes with phase2_role=%s", args.role)
        return 1

    ids: list[str] = []
    with open(args.metadata) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r.get("genome_id") not in genomes:
                continue
            if r.get("eligible") not in {"True", "true", "1"}:
                continue
            bl = r.get("broad_label", "")
            if not bl or bl in NON_EVAL_LABELS:
                continue
            cid = (r.get("cds_id") or "").strip()
            if cid:
                ids.append(cid)

    if len(ids) < 100:
        LOG.error("too few atlas members (%d)", len(ids))
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(ids) + "\n")
    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "role": args.role,
        "n_genomes": len(genomes),
        "n_members": len(ids),
        "panel_sha256": file_sha256(args.panel),
        "metadata_sha256": file_sha256(args.metadata),
        "output_sha256": file_sha256(args.output),
    }
    args.output.with_suffix(".provenance.json").write_text(
        json.dumps(side, indent=2) + "\n"
    )
    LOG.info("wrote %s n_members=%d genomes=%d role=%s",
             args.output, len(ids), len(genomes), args.role)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
