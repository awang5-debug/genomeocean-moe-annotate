#!/usr/bin/env python3
"""Write phase0/features/feature_manifest.json from available .npy views."""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import git_head_sha  # noqa: E402

LOG = logging.getLogger("feature_manifest")

VIEW_META = {
    "F1": "Raw router: mean router probabilities across tokens, 12 layers × 8 experts",
    "F2": "CLR-transformed router (from F1)",
    "F3": "Top-1 expert histogram per layer (mean over tokens)",
    "F4": "Top-2 expert-pair histogram per layer",
    "F5": "Expert-path transitions (11×64) + per-layer top-1 entropy (12)",
    "F7": "Standardized concat(F2, F5) — plan PRIMARY_VIEW candidate",
    "F9_300": "Window-level MoE F1 over centered 300 bp window in each CDS",
    "F9_600": "Window-level MoE F1 over centered 600 bp window in each CDS",
    "F9_900": "Window-level MoE F1 over centered 900 bp window in each CDS",
    "F9": "Standardized concat(F9_300, F9_600, F9_900)",
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/features/feature_manifest.json"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    with open(args.metadata) as f:
        n_rows = sum(1 for _ in csv.DictReader(f, delimiter="\t"))

    views: dict[str, dict] = {}
    for name, desc in VIEW_META.items():
        path = args.features_dir / f"{name}.npy"
        if not path.is_file():
            continue
        arr = np.load(path, mmap_mode="r")
        views[name] = {
            "description": desc,
            "path": f"phase0/features/{name}.npy",
            "dtype": "float32",
            "shape": [int(arr.shape[0]), int(arr.shape[1]) if arr.ndim > 1 else 1],
            "n_finite_rows": int(np.isfinite(arr).all(axis=1).sum()) if arr.ndim == 2 else 0,
        }

    doc = {
        "schema_version": "0.1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_rows": n_rows,
        "row_alignment": "matches cds_metadata.tsv row order exactly",
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "views": views,
        "primary_view_candidate": (
            "F9" if "F9" in views else ("F7" if "F7" in views else ("F2" if "F2" in views else None))
        ),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    LOG.info("wrote %s (%d views)", args.output, len(views))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
