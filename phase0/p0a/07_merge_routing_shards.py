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

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.moe_feature_views import POOLING_F1_NPZ_KEYS  # noqa: E402

LOG = logging.getLogger("merge_routing")

POOLING_NPZ_KEYS = POOLING_F1_NPZ_KEYS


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
    f3_list: list[np.ndarray] = []
    f4_list: list[np.ndarray] = []
    f5_list: list[np.ndarray] = []
    f9_300_list: list[np.ndarray] = []
    f9_600_list: list[np.ndarray] = []
    f9_900_list: list[np.ndarray] = []
    pooling_lists: dict[str, list[np.ndarray]] = {k: [] for k in POOLING_NPZ_KEYS}
    meta: list[dict] = []
    n_extended_shards = 0
    for shard in shard_dirs:
        fp_path = shard / f"{args.model_name}_fingerprints.npz"
        meta_path = shard / f"{args.model_name}_metadata.json"
        with np.load(fp_path) as z:
            fps_list.append(z["fingerprints"])
            if all(k in z.files for k in ("f3", "f4", "f5", "f9_300", "f9_600", "f9_900")):
                n_extended_shards += 1
                f3_list.append(z["f3"])
                f4_list.append(z["f4"])
                f5_list.append(z["f5"])
                f9_300_list.append(z["f9_300"])
                f9_600_list.append(z["f9_600"])
                f9_900_list.append(z["f9_900"])
                for pk in POOLING_NPZ_KEYS:
                    if pk in z.files:
                        pooling_lists[pk].append(z[pk])
            elif any(k in z.files for k in ("f3", "f4", "f5", "f9_300", "f9_600", "f9_900")):
                LOG.error(
                    "%s: partial extended keys — re-run GPU extraction for this genome",
                    shard.name,
                )
                return 1
        with open(meta_path) as f:
            meta.extend(json.load(f))
        LOG.info("%s: %d genes", shard.name, len(fps_list[-1]))

    n_shards = len(shard_dirs)
    has_extended = n_extended_shards == n_shards
    if 0 < n_extended_shards < n_shards:
        LOG.error(
            "mixed shards: %d/%d have f3/f4/f5 — re-run full GPU array",
            n_extended_shards, n_shards,
        )
        return 1

    fingerprints = np.concatenate(fps_list, axis=0) if fps_list else np.zeros((0, 96))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out_fp = args.output_dir / f"{args.output_model_name}_fingerprints.npz"
    out_meta = args.output_dir / f"{args.output_model_name}_metadata.json"
    if has_extended:
        f3 = np.concatenate(f3_list, axis=0)
        f4 = np.concatenate(f4_list, axis=0)
        f5 = np.concatenate(f5_list, axis=0)
        f9_300 = np.concatenate(f9_300_list, axis=0)
        f9_600 = np.concatenate(f9_600_list, axis=0)
        f9_900 = np.concatenate(f9_900_list, axis=0)
        save_pooling = {
            k: np.concatenate(v, axis=0) for k, v in pooling_lists.items() if v
        }
        missing_pool = [k for k in POOLING_NPZ_KEYS if k not in save_pooling]
        if missing_pool:
            LOG.error(
                "extended shards missing pooling keys %s — re-run GPU extraction "
                "with eval_routing_fingerprint.py at commit ab909ae+",
                missing_pool,
            )
            return 1
        np.savez_compressed(
            out_fp,
            fingerprints=fingerprints,
            f3=f3,
            f4=f4,
            f5=f5,
            f9_300=f9_300,
            f9_600=f9_600,
            f9_900=f9_900,
            **save_pooling,
        )
        if save_pooling:
            LOG.info("merged pooling keys: %s", ", ".join(sorted(save_pooling)))
        LOG.info("merged extended views F1+F3+F4+F5+F9_*")
    else:
        np.savez_compressed(out_fp, fingerprints=fingerprints)
        LOG.warning("shards lack f3/f4/f5 — only F1 merged (re-run GPU extraction)")
    with open(out_meta, "w") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")

    LOG.info("merged %d shards → %d genes, dim=%d → %s",
             len(shard_dirs), len(meta), fingerprints.shape[1] if fingerprints.size else 0,
             args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
