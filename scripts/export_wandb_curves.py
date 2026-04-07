#!/usr/bin/env python3
"""
Export training dynamics (val_loss, train_loss, lr vs step) from WandB output.log files.

Parses the structured training log lines from wandb run directories.
Stitches multiple resume segments per model and deduplicates by step.

No container needed — runs on login node.

Usage:
    python export_wandb_curves.py                        # pilot3 (default)
    python export_wandb_curves.py --pilot pilot2         # pilot2 chains
    python export_wandb_curves.py --pilot pilot3 --output custom/path.json
"""

import argparse
import json
import logging
import os
import re
from collections import defaultdict
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

WANDB_DIR = Path("/global/scratch/users/junhohong2028/genomeocean_moe/outputs/wandb")

# Resume chains: ordered list of run IDs covering the full training for each model.
# Identified by matching output.log checkpoint paths to pilot names.
PILOT2_RESUME_CHAINS = {
    "dense_200m": ["b29uycsx", "o260qrc5", "5si9m3wy"],       # 0-74474, 74000-205372, 204001-217999
    "moe_upcycled": ["up4g9pde", "gir3yldb", "i7wobuzp"],     # 0-74235, 74000-162066, 162001-217999
    "moe_scratch": ["0qv6jj5s", "nyecgjcp"],                   # 0-73616, 72001-217999
}

PILOT3_RESUME_CHAINS = {
    "moe_upcycled": ["kl0jvrgo", "czajwjvk"],    # 0-26891, 26500-49999
    "moe_scratch": ["f2i0jfy7", "gkdx43mh"],      # 0-25095, 25000-49999
}

PILOT_CHAINS = {
    "pilot2": PILOT2_RESUME_CHAINS,
    "pilot3": PILOT3_RESUME_CHAINS,
}


def find_run_dir(run_id: str) -> Path | None:
    """Find the wandb run directory for a given run ID."""
    matches = list(WANDB_DIR.glob(f"run-*-{run_id}"))
    return matches[0] if matches else None


def parse_output_log(log_path: Path) -> list[dict]:
    """
    Parse training metrics from a WandB output.log file.

    Expected line format:
        Training epoch 0, iteration 162001/217999 | global_batch_size: 64 | val_loss: 5.738 | lr: 1.258e-05 | consumed_samples: 10368128 | global_step: 162001 | reduced_train_loss: 5.744
    """
    history = []
    # Pattern matches "key: value" pairs separated by " | "
    metric_pattern = re.compile(
        r"global_step:\s*(\d+).*?"
        r"(?:val_loss:\s*([\d.eE+-]+))?"
        r".*?"
        r"(?:lr:\s*([\d.eE+-]+))?"
        r".*?"
        r"(?:reduced_train_loss:\s*([\d.eE+-]+))?"
    )

    try:
        with open(log_path) as f:
            for line in f:
                if "global_step:" not in line:
                    continue

                # Extract all key: value pairs from the line
                pairs = {}
                for segment in line.split("|"):
                    segment = segment.strip()
                    match = re.match(r"([\w_]+):\s*([\d.eE+-]+)", segment)
                    if match:
                        pairs[match.group(1)] = match.group(2)

                step = pairs.get("global_step")
                if step is None:
                    continue

                entry = {"step": int(step)}
                if "val_loss" in pairs:
                    entry["val_loss"] = float(pairs["val_loss"])
                if "reduced_train_loss" in pairs:
                    entry["train_loss"] = float(pairs["reduced_train_loss"])
                if "lr" in pairs:
                    entry["lr"] = float(pairs["lr"])

                if len(entry) > 1:
                    history.append(entry)
    except Exception as e:
        logging.error("Failed to parse %s: %s", log_path, e)

    return history


def deduplicate_and_sort(history: list[dict]) -> list[dict]:
    """Deduplicate by step (keep first occurrence) and sort.

    Runs are processed in chronological order, so the first run's data
    is preferred for overlapping steps at resume boundaries.
    """
    by_step = {}
    for entry in history:
        step = entry["step"]
        if step not in by_step:
            by_step[step] = dict(entry)
    return sorted(by_step.values(), key=lambda x: x["step"])


def main():
    parser = argparse.ArgumentParser(description="Export training curves to JSON")
    parser.add_argument(
        "--pilot",
        type=str,
        default="pilot3",
        choices=list(PILOT_CHAINS.keys()),
        help="Pilot to export (default: pilot3). Selects resume chain and output subdir.",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output JSON path (default: experiments/results/<pilot>/training_dynamics.json)",
    )
    args = parser.parse_args()

    chains = PILOT_CHAINS[args.pilot]
    if args.output is None:
        args.output = f"experiments/results/{args.pilot}/training_dynamics.json"

    result = {}

    for label, run_ids in chains.items():
        all_entries = []
        for run_id in run_ids:
            run_dir = find_run_dir(run_id)
            if run_dir is None:
                logging.warning("Run directory not found for %s (model: %s)", run_id, label)
                continue

            log_path = run_dir / "files" / "output.log"
            if not log_path.exists():
                logging.warning("No output.log in %s", run_dir)
                continue

            entries = parse_output_log(log_path)
            logging.info("%s run %s: %d entries (steps %d-%d)",
                         label, run_id, len(entries),
                         entries[0]["step"] if entries else 0,
                         entries[-1]["step"] if entries else 0)
            all_entries.extend(entries)

        cleaned = deduplicate_and_sort(all_entries)
        result[label] = cleaned
        if cleaned:
            logging.info("%s total: %d unique steps (%d-%d)",
                         label, len(cleaned), cleaned[0]["step"], cleaned[-1]["step"])
        else:
            logging.warning("%s: no data extracted", label)

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(result, f, indent=2)

    logging.info("Written to %s", args.output)


if __name__ == "__main__":
    main()
