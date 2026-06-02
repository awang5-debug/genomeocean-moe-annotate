"""
Re-render training_dynamics figure to include pilot4-upcycled (lr=4e-4).

Pilot4 wandb chain (identified by config containing 'pilot4_dropout05'):
  - run-20260409_063947-4dliryg5  (steps 0 ... ~22347)
  - run-20260414_212814-d60n07h1  (steps 22000 ... 49999)

Saves PNG to experiments/figures/training_dynamics_v2.png.
"""
import json, re
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

WANDB = Path("/global/scratch/users/junhohong2028/genomeocean_moe/outputs/wandb")
TD_JSON = Path("/global/scratch/users/junhohong2028/genomeocean-moe/experiments/results/main/training_dynamics.json")
OUT_PNG = Path("/global/scratch/users/junhohong2028/genomeocean-moe/experiments/figures/training_dynamics_v2.png")

PILOT4_CHAIN = ["4dliryg5", "d60n07h1"]


def parse_log(log_path: Path):
    """Return list of {step, val_loss} from a wandb output.log."""
    entries = []
    pat_step = re.compile(r"global_step:\s*(\d+)")
    pat_val = re.compile(r"val_loss:\s*([\d.eE+\-]+)")
    with open(log_path) as f:
        for line in f:
            if "global_step:" not in line or "val_loss:" not in line:
                continue
            ms = pat_step.search(line); mv = pat_val.search(line)
            if ms and mv:
                try:
                    entries.append({"step": int(ms.group(1)), "val_loss": float(mv.group(1))})
                except ValueError:
                    pass
    return entries


def collect_chain(run_ids):
    """Concatenate and deduplicate (last-wins for duplicated steps)."""
    by_step = {}
    for rid in run_ids:
        matches = list(WANDB.glob(f"run-*-{rid}"))
        if not matches:
            print(f"  missing run {rid}")
            continue
        log = matches[0] / "files" / "output.log"
        entries = parse_log(log)
        print(f"  {rid}: {len(entries)} val_loss entries")
        for e in entries:
            by_step[e["step"]] = e["val_loss"]
    out = sorted(by_step.items())
    return np.array([s for s, _ in out]), np.array([v for _, v in out])


def filter_val_loss(entries):
    """From the pilot3 training_dynamics.json entries, return steps+val_loss arrays."""
    fil = [e for e in entries if "val_loss" in e and e["val_loss"] is not None]
    return (np.array([e["step"] for e in fil]),
            np.array([e["val_loss"] for e in fil]))


def subsample(steps, vals, max_pts=500):
    if len(steps) <= max_pts:
        return steps, vals
    stride = max(1, len(steps) // max_pts)
    idx = list(range(0, len(steps), stride))
    if idx[-1] != len(steps) - 1:
        idx.append(len(steps) - 1)
    return steps[idx], vals[idx]


def main():
    print("Loading pilot3 training_dynamics.json ...")
    td = json.load(open(TD_JSON))
    p3_up_steps, p3_up_vals = filter_val_loss(td.get("moe_upcycled", []))
    p3_sc_steps, p3_sc_vals = filter_val_loss(td.get("moe_scratch", []))
    print(f"  pilot3-upcycled: {len(p3_up_steps)} pts, final {p3_up_vals[-1]:.3f}")
    print(f"  pilot3-scratch : {len(p3_sc_steps)} pts, final {p3_sc_vals[-1]:.3f}")

    print("Parsing pilot4 wandb chain ...")
    p4_steps, p4_vals = collect_chain(PILOT4_CHAIN)
    print(f"  pilot4-upcycled: {len(p4_steps)} pts, final {p4_vals[-1]:.3f}")

    # Subsample
    p3_up_steps, p3_up_vals = subsample(p3_up_steps, p3_up_vals)
    p3_sc_steps, p3_sc_vals = subsample(p3_sc_steps, p3_sc_vals)
    p4_steps,    p4_vals    = subsample(p4_steps,    p4_vals)

    # Colors (match existing palette; pilot4 in deep orange — warmer LR)
    C_UPC = "#D65F5F"     # pilot3 upcycled (red-pink)
    C_SCR = "#B47CC7"     # pilot3 scratch (purple-pink)
    C_P4  = "#E07B00"     # pilot4 upcycled, matched LR (deep orange)

    fig, ax = plt.subplots(figsize=(7.6, 3.8))

    ax.plot(p3_up_steps, p3_up_vals, color=C_UPC, lw=1.4, label="MoE-Upcycled (pilot3, lr=5e-5)")
    ax.plot(p3_sc_steps, p3_sc_vals, color=C_SCR, lw=1.4, label="MoE-Scratch (pilot3, lr=4e-4)")
    ax.plot(p4_steps,    p4_vals,    color=C_P4,  lw=1.6, label="MoE-Upcycled (pilot4, lr=4e-4)")

    # Reference horizontal lines
    refs = [("GO-100M", 6.072, "dotted"),
            ("GO-500M", 5.732, "dashed"),
            ("GO-4B",   5.437, "dashdot")]
    for name, val, ls in refs:
        ax.axhline(y=val, color="gray", linestyle=ls, lw=0.9, alpha=0.7)

    # Force x-limits then place labels at right edge
    xmax = max(p3_up_steps[-1], p3_sc_steps[-1], p4_steps[-1])
    ax.set_xlim(0, xmax * 1.20)
    for name, val, _ in refs:
        ax.text(xmax * 1.005, val, f"  {name} ({val:.3f})",
                va="center", ha="left", fontsize=7.5, color="gray")

    ax.set_xlabel("Training Step")
    ax.set_ylabel("Validation Loss")
    ax.legend(loc="upper right", fontsize=8.5, framealpha=0.92)
    ax.grid(True, alpha=0.15)
    plt.tight_layout()

    # Save high-DPI PNG for embedding
    fig.savefig(OUT_PNG, dpi=220, bbox_inches="tight")
    print(f"Saved → {OUT_PNG}")

    # Print final numbers for the summary table
    print("\nFinal val_loss summary:")
    print(f"  pilot3-upcycled (lr=5e-5): {p3_up_vals[-1]:.3f}")
    print(f"  pilot3-scratch  (lr=4e-4): {p3_sc_vals[-1]:.3f}")
    print(f"  pilot4-upcycled (lr=4e-4): {p4_vals[-1]:.3f}")


if __name__ == "__main__":
    main()
