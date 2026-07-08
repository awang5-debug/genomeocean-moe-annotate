#!/usr/bin/env python3
"""Verify MoE feature arrays after merge (fail fast before long eval jobs).

Checks shard count, merged NPZ keys, aligned .npy shapes, and finite-row counts.
Use --require-extended after GPU re-extract that should produce F3–F7.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np

LOG = logging.getLogger("verify_moe")

REQUIRED_ALWAYS = ("F1", "F2")
REQUIRED_EXTENDED = ("F3", "F4", "F5", "F7")
OPTIONAL_WINDOWED = ("F9_300", "F9_600", "F9_900", "F9")
DEFAULT_MIN_FINITE_FRAC = 0.85


def check_npy(path: Path, n_rows: int) -> tuple[int, float]:
    arr = np.load(path, mmap_mode="r")
    if arr.shape[0] != n_rows:
        raise ValueError(f"{path.name}: rows {arr.shape[0]} != metadata {n_rows}")
    if arr.ndim != 2:
        raise ValueError(f"{path.name}: expected 2-D, got {arr.shape}")
    finite = int(np.isfinite(arr).all(axis=1).sum())
    frac = finite / n_rows if n_rows else 0.0
    return finite, frac


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--routing-shards", type=Path, default=Path("phase0/features/routing_shards"))
    p.add_argument("--routing-merged", type=Path, default=Path("phase0/features/routing_merged"))
    p.add_argument("--model-name", default="moe_f1")
    p.add_argument("--expected-shards", type=int, default=0,
                   help="Require this many genome shards (0 = count fasta under repo).")
    p.add_argument("--require-extended", action="store_true",
                   help="Fail unless F3,F4,F5,F7 exist with sufficient finite rows.")
    p.add_argument("--min-finite-frac", type=float, default=DEFAULT_MIN_FINITE_FRAC)
    p.add_argument("--manifest", type=Path, default=Path("phase0/features/feature_manifest.json"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    errors: list[str] = []

    expected = args.expected_shards
    if expected <= 0:
        fasta_dir = args.features_dir.parent / "genomes" / "fasta"
        if fasta_dir.is_dir():
            expected = sum(1 for _ in fasta_dir.glob("*.fna"))
        if expected <= 0:
            expected = 20
            LOG.warning("cannot count genomes — defaulting expected_shards=20")

    n_shards = sum(
        1 for d in args.routing_shards.iterdir()
        if d.is_dir() and (d / f"{args.model_name}_fingerprints.npz").is_file()
    )
    LOG.info("routing shards: %d (expected %d)", n_shards, expected)
    if n_shards < expected:
        errors.append(f"only {n_shards}/{expected} genome shards present")

    merged_npz = args.routing_merged / f"{args.model_name}_merged_fingerprints.npz"
    has_merged_extended = False
    if merged_npz.is_file():
        with np.load(merged_npz) as z:
            keys = list(z.files)
            has_merged_extended = all(k in keys for k in ("f3", "f4", "f5"))
            LOG.info("merged NPZ keys: %s", keys)
            if args.require_extended and not has_merged_extended:
                errors.append("merged NPZ missing f3/f4/f5 — GPU re-extract incomplete?")
    elif args.require_extended:
        errors.append(f"missing merged NPZ: {merged_npz}")

    n_rows = 0
    if args.manifest.is_file():
        with open(args.manifest) as f:
            n_rows = int(json.load(f).get("n_rows", 0))
    if not n_rows and (args.features_dir / "F1.npy").is_file():
        n_rows = int(np.load(args.features_dir / "F1.npy", mmap_mode="r").shape[0])
    if not n_rows:
        errors.append("cannot determine n_rows (no manifest or F1.npy)")

    report_lines = ["# MoE feature verification", ""]
    for name in REQUIRED_ALWAYS + (REQUIRED_EXTENDED if args.require_extended else ()) + OPTIONAL_WINDOWED:
        path = args.features_dir / f"{name}.npy"
        if not path.is_file():
            if name in REQUIRED_ALWAYS or (args.require_extended and name in REQUIRED_EXTENDED):
                errors.append(f"missing {path}")
            else:
                LOG.warning("optional missing: %s", path)
            continue
        finite, frac = check_npy(path, n_rows)
        report_lines.append(f"- **{name}**: shape row-aligned, {finite}/{n_rows} finite ({frac:.1%})")
        LOG.info("%s: %d/%d finite (%.1f%%)", name, finite, n_rows, 100 * frac)
        if name in REQUIRED_ALWAYS and frac < args.min_finite_frac:
            errors.append(f"{name}: only {frac:.1%} finite rows (min {args.min_finite_frac:.0%})")
        if args.require_extended and name in REQUIRED_EXTENDED and frac < args.min_finite_frac:
            errors.append(f"{name}: only {frac:.1%} finite rows (min {args.min_finite_frac:.0%})")

    report_path = args.features_dir / "feature_verify_report.md"
    report_lines.extend(["", "extended_required" if args.require_extended else "extended_optional"])
    if errors:
        report_lines.extend(["", "## ERRORS", ""] + [f"- {e}" for e in errors])
    else:
        report_lines.append("\n**Status: OK**")
    report_path.write_text("\n".join(report_lines) + "\n")
    LOG.info("wrote %s", report_path)

    if errors:
        for e in errors:
            LOG.error("%s", e)
        return 1
    LOG.info("verification passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
