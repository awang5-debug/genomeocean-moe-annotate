#!/usr/bin/env python3
"""Build / verify Phase 1C durable artifact manifest (hygiene before win/harm audit).

Restores referenced G1/G2/G3 per-query paths when ``--lrc-repo`` is readable,
otherwise records expected paths and missing hashes so the audit cannot run
silently on incomplete inputs.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase1c_artifact_manifest")

REQUIRED_RELATIVE = (
    "phase0/retrieval/geometry_g1_broad_per_query.tsv",
    "phase0/retrieval/geometry_g1_family_per_query.tsv",
    "phase0/retrieval/geometry_g1_broad_per_query_atlas_ids.tsv",
    "phase0/retrieval/geometry_g1_family_per_query_atlas_ids.tsv",
    "phase0/reports/geometry_retrieval_summary.json",
    "phase0/reports/probe_beyond_bc3.json",
    "phase0/reports/diamond_family_ceiling.json",
)

OPTIONAL_RELATIVE = (
    "phase0/reports/probe_beyond_bc3_predictions.tsv",
    "phase0/diamond/reference_g3/shared_query_ids.tsv",
    "phase0/diamond/reference_g3/diamond_per_query.tsv",
    "phase0/cds/cds_metadata.tsv",
    "phase0/labels/family_labels_hmmer.tsv",
)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--repo", type=Path, default=Path("."))
    p.add_argument(
        "--lrc-repo", type=Path, default=None,
        help="Optional LRC checkout to copy missing per-query artifacts from",
    )
    p.add_argument(
        "--output", type=Path,
        default=Path("phase0/reports/phase1c_durable_artifact_manifest.json"),
    )
    p.add_argument("--copy-missing", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    repo = args.repo.resolve()
    entries: list[dict] = []
    missing_required = []
    for rel in REQUIRED_RELATIVE + OPTIONAL_RELATIVE:
        dest = repo / rel
        required = rel in REQUIRED_RELATIVE
        if args.copy_missing and args.lrc_repo and not dest.is_file():
            src = args.lrc_repo / rel
            if src.is_file():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
                LOG.info("copied %s", rel)
        present = dest.is_file()
        entry = {
            "path": rel,
            "required": required,
            "present": present,
            "sha256": file_sha256(dest) if present else None,
            "bytes": dest.stat().st_size if present else None,
        }
        entries.append(entry)
        if required and not present:
            missing_required.append(rel)

    g1 = repo / "phase0/reports/geometry_retrieval_summary.json"
    g1_meta = {}
    if g1.is_file():
        g1_meta = json.loads(g1.read_text())
    payload = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(repo),
        "g1_code_commit": g1_meta.get("code_commit"),
        "panel_fingerprint_sha256": g1_meta.get("panel_fingerprint_sha256"),
        "audit_ready": len(missing_required) == 0,
        "missing_required": missing_required,
        "artifacts": entries,
        "notes": (
            "Win/harm audit must refuse to run unless audit_ready is true. "
            "Large matrices may remain on LRC; required per-query TSVs must be "
            "present locally or under --lrc-repo with --copy-missing."
        ),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2) + "\n")
    LOG.info("wrote %s audit_ready=%s", args.output, payload["audit_ready"])
    if missing_required:
        LOG.error("missing required artifacts: %s", missing_required)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
