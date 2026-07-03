#!/usr/bin/env python3
"""Merge per-genome routing fingerprint shards into one NPZ + metadata JSON.

Used after SLURM array jobs (one genome per task) write:
  <routing_dir>/<genome>/<model_name>_fingerprints.npz
  <routing_dir>/<genome>/<model_name>_metadata.json

Stdlib + numpy.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import numpy as np

LOG = logging.getLogger("merge_routing")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--routing_dir", type=Path, required=True)
    p.add_argument("--model_name", default="moe_f1")
    p.add_argument("--output_dir", type=Path, required=True)
    p.add_argument("--output_model_name", default="moe_f1_merged")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    shard_dirs = sorted(
        d for d in args.routing_dir.iterdir()
        if d.is_dir() and (d / f"{args.model_name}_fingerprints.npz").exists()
    )
    if not shard_dirs:
        LOG.error("no shards under %s (model_name=%s)", args.routing_dir, args.model_name)
        return 1

    fps_list: list[np.ndarray] = []
    meta: list[dict] = []
    for shard in shard_dirs:
        fp_path = shard / f"{args.model_name}_fingerprints.npz"
        meta_path = shard / f"{args.model_name}_metadata.json"
        with np.load(fp_path) as z:
            fps_list.append(z["fingerprints"])
        with open(meta_path) as f:
            meta.extend(json.load(f))
        LOG.info("%s: %d genes", shard.name, len(fps_list[-1]))

    fingerprints = np.concatenate(fps_list, axis=0) if fps_list else np.zeros((0, 96))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out_fp = args.output_dir / f"{args.output_model_name}_fingerprints.npz"
    out_meta = args.output_dir / f"{args.output_model_name}_metadata.json"
    np.savez_compressed(out_fp, fingerprints=fingerprints)
    with open(out_meta, "w") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    LOG.info("merged %d shards → %d genes, dim=%d → %s",
             len(shard_dirs), len(meta), fingerprints.shape[1] if fingerprints.size else 0,
             args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
