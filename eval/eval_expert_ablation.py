#!/usr/bin/env python3
"""
Expert ablation causal test on reference genomes (mcore / NeMo loader).

Loads a Megatron-Core MoE checkpoint via the same pathway as
`eval_expert_specialization.py` / `eval_val_loss.py`, installs a router mask
that forces top-k routing to avoid selected experts, and measures per-class
cross-entropy loss on the 5 reference genomes for each ablation condition.

Ablation semantics: for each layer l with a non-empty ablated-experts set
{e1, e2, ...}, we instance-level monkey-patch `router.gating` to return raw
logits with the ablated columns set to a very negative value. The router's
subsequent softmax → top-k then never selects those experts; all other
weights and activations are unchanged. This is the clean counterfactual
"loss when the router cannot use this expert", the right causal test for
expert-level specialization.

For every condition we report:
  * per-class mean CE loss (intergenic, CDS, ncRNA, tRNA, rRNA) with counts
  * delta vs the baseline condition
  * difference-in-differences vs CDS (Delta_c - Delta_CDS) to isolate
    class-specific effects
  * paired t-test of per-window class-mean CE vs baseline

Reuses annotation helpers (BOUNDARY_ID, CLASS_NAMES, load_fasta,
load_annotations_tsv, build_bp_class_array, build_token_coordinate_map,
assign_token_classes) from `eval_expert_specialization.py`.

Usage:
    python eval/eval_expert_ablation.py \
        --checkpoint /path/to/main_dropout05/stage1/step-step=49999-last \
        --config configs/config_100m_moe.yaml \
        --tokenizer DOEJGI/GenomeOcean-4B \
        --model-label moe_upcycled \
        --genomes-dir data/reference_genomes/fasta \
        --annotations-dir data/reference_genomes/annotations \
        --conditions-json eval/ablation_conditions.json \
        --output-json experiments/results/main/ablation/moe_upcycled.json
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from transformers import AutoTokenizer

# Shared loaders (mcore-backed)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_utils import init_distributed, init_parallel_state, load_moe_model  # noqa: E402
from eval_expert_specialization import (  # noqa: E402
    BOUNDARY_ID,
    CLASS_NAMES,
    assign_token_classes,
    build_bp_class_array,
    build_token_coordinate_map,
    load_annotations_tsv,
    load_fasta,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

GENOMES = [
    "bsubtilis_168",
    "ecoli_k12",
    "mtb_h37rv",
    "paeruginosa_pao1",
    "saureus_nctc8325",
]

# -----------------------------------------------------------------------------
# Ablation hook management
# -----------------------------------------------------------------------------

# Global ablation state: dict[layer_idx] -> list[expert_idx]
# Mutated between conditions; the patched router.gating reads this on every
# forward pass.
_ABLATION_STATE: dict[int, list[int]] = {}
# Large negative that safely survives bf16 and kills a softmax entry
_MASK_VALUE = -1.0e9


def _make_masked_gating(layer_idx: int, original_gating):
    """Return a replacement for `router.gating` that masks ablated expert columns.

    Since `original_gating` is a bound method on the router instance, the
    replacement can be stored as a plain function on the instance (it will
    shadow the class-level method without needing `self`).
    """

    def masked_gating(input_hidden):
        logits = original_gating(input_hidden)
        experts = _ABLATION_STATE.get(layer_idx)
        if not experts:
            return logits
        logits = logits.clone()
        # logits shape: [..., num_experts] (possibly reshaped later by the router)
        for e in experts:
            logits[..., e] = _MASK_VALUE
        return logits

    return masked_gating


def install_ablation_hooks(mc_model) -> int:
    """Monkey-patch `gating` on every MoE router in the model.

    Returns the number of routers patched.
    """
    n_patched = 0
    if not hasattr(mc_model, "decoder") or not hasattr(mc_model.decoder, "layers"):
        raise RuntimeError("mc_model has no decoder.layers; unexpected architecture")
    for i, layer in enumerate(mc_model.decoder.layers):
        mlp = getattr(layer, "mlp", None)
        if mlp is None:
            continue
        router = getattr(mlp, "router", None)
        if router is None:
            continue
        if not hasattr(router, "gating"):
            raise RuntimeError(
                f"Layer {i} router has no .gating method; mcore version mismatch"
            )
        original = router.gating
        router.gating = _make_masked_gating(i, original)  # instance attribute
        n_patched += 1
    return n_patched


def set_ablation(condition: dict) -> None:
    """Update the global ablation state from a condition dict."""
    _ABLATION_STATE.clear()
    for spec in condition.get("ablations", []):
        layer = int(spec["layer"])
        expert = int(spec["expert"])
        _ABLATION_STATE.setdefault(layer, []).append(expert)


# -----------------------------------------------------------------------------
# Logits capture via forward hook on the LM head
# -----------------------------------------------------------------------------


class LogitsCapture:
    """Forward hook that stashes the output of `mc_model.output_layer`."""

    def __init__(self) -> None:
        self.logits: torch.Tensor | None = None

    def __call__(self, module, inputs, output) -> None:
        # ColumnParallelLinear may return (output, bias) or just output
        if isinstance(output, tuple):
            self.logits = output[0]
        else:
            self.logits = output


def install_logits_hook(mc_model) -> tuple[LogitsCapture, object]:
    if not hasattr(mc_model, "output_layer"):
        raise RuntimeError("mc_model has no output_layer; cannot capture logits")
    cap = LogitsCapture()
    handle = mc_model.output_layer.register_forward_hook(cap)
    return cap, handle


# -----------------------------------------------------------------------------
# Per-genome windowing and class labels
# -----------------------------------------------------------------------------


def build_contig_windows(
    sequence: str,
    annotations: list[tuple[int, int, str]],
    tokenizer,
    seq_length: int,
    purity_threshold: float,
) -> list[dict]:
    """
    Non-overlapping `seq_length`-token windows from a single contig.
    The last window of each contig is padded (tokens=0, classes=BOUNDARY_ID)
    to seq_length so every batch sample has a uniform shape.

    Returns list of dicts with keys:
        input_ids: (seq_length,) int64
        classes:   (seq_length,) uint8 of class labels (BOUNDARY_ID = excluded)
    """
    contig_len = len(sequence)
    if contig_len < 2:
        return []
    bp_class = build_bp_class_array(contig_len, annotations)
    token_coords, token_ids = build_token_coordinate_map(sequence, tokenizer)
    labels, _ = assign_token_classes(token_coords, bp_class, purity_threshold)

    windows = []
    n_tok = len(token_ids)
    if n_tok < 2:
        return []
    token_ids_np = np.asarray(token_ids, dtype=np.int64)
    labels_np = np.asarray(labels, dtype=np.uint8)
    for start in range(0, n_tok, seq_length):
        end = min(start + seq_length, n_tok)
        if end - start < 2:
            break
        chunk_ids = token_ids_np[start:end]
        chunk_classes = labels_np[start:end]
        if end - start < seq_length:
            pad_len = seq_length - (end - start)
            chunk_ids = np.concatenate(
                [chunk_ids, np.zeros(pad_len, dtype=np.int64)]
            )
            chunk_classes = np.concatenate(
                [chunk_classes, np.full(pad_len, BOUNDARY_ID, dtype=np.uint8)]
            )
        windows.append({"input_ids": chunk_ids, "classes": chunk_classes})
    return windows


def load_all_genomes(
    genomes_dir: Path,
    annotations_dir: Path,
    tokenizer,
    seq_length: int,
    purity_threshold: float,
) -> dict:
    """Load every reference genome and pre-build its (input_ids, classes) windows."""
    out: dict = {}
    for genome in GENOMES:
        fasta_path = genomes_dir / f"{genome}.fna"
        annot_path = annotations_dir / f"{genome}.tsv"
        if not fasta_path.exists():
            logging.warning("Skipping %s: fasta not found", genome)
            continue
        if not annot_path.exists():
            logging.warning("Skipping %s: annotation not found", genome)
            continue

        contigs = load_fasta(str(fasta_path))
        annots = load_annotations_tsv(str(annot_path))
        windows_all: list[dict] = []
        for contig_name, sequence in contigs.items():
            if len(sequence) < 100:
                continue
            contig_annots = annots.get(contig_name, [])
            windows_all.extend(
                build_contig_windows(
                    sequence,
                    contig_annots,
                    tokenizer,
                    seq_length,
                    purity_threshold,
                )
            )
        n_tokens = sum(
            int((w["classes"] != BOUNDARY_ID).sum()) for w in windows_all
        )
        logging.info(
            "  %s: %d windows, %d non-boundary tokens", genome, len(windows_all), n_tokens
        )
        out[genome] = windows_all
    return out


# -----------------------------------------------------------------------------
# Per-class loss accumulator
# -----------------------------------------------------------------------------


class ClassLossAccumulator:
    """Accumulates per-class CE loss sums and counts across windows."""

    def __init__(self, num_classes: int):
        self.num_classes = num_classes
        self.sum_per_class = np.zeros(num_classes, dtype=np.float64)
        self.n_per_class = np.zeros(num_classes, dtype=np.int64)
        # Per-window record of (class-mean loss, count) for paired tests
        self.per_window: list[dict] = []

    def update(self, losses: np.ndarray, target_classes: np.ndarray) -> None:
        """
        losses: (L,) float, per-position CE.
        target_classes: (L,) uint8, the class of the token being predicted at
        each position. Entries equal to BOUNDARY_ID are skipped.
        """
        valid = target_classes != BOUNDARY_ID
        if not valid.any():
            # still log an empty record to keep per-window alignment
            self.per_window.append({})
            return
        cls = target_classes[valid].astype(np.int64)
        ls = losses[valid].astype(np.float64)
        np.add.at(self.sum_per_class, cls, ls)
        np.add.at(self.n_per_class, cls, np.ones_like(cls, dtype=np.int64))

        rec: dict[int, tuple[float, int]] = {}
        for c in range(self.num_classes):
            m = cls == c
            if m.any():
                rec[c] = (float(ls[m].mean()), int(m.sum()))
        self.per_window.append(rec)

    def mean_per_class(self) -> np.ndarray:
        mean = np.full(self.num_classes, np.nan, dtype=np.float64)
        mask = self.n_per_class > 0
        mean[mask] = self.sum_per_class[mask] / self.n_per_class[mask]
        return mean


# -----------------------------------------------------------------------------
# Core eval loop
# -----------------------------------------------------------------------------


def _make_batch(
    input_ids: torch.Tensor, device: torch.device
) -> dict:
    """Build a Megatron-style batch dict for validation_step."""
    B, L = input_ids.shape
    return {
        "tokens": input_ids,
        "position_ids": torch.arange(L, dtype=torch.long, device=device)
        .unsqueeze(0)
        .expand(B, L),
        "labels": input_ids.clone(),
        "loss_mask": torch.ones(B, L, dtype=torch.float32, device=device),
        "attention_mask": torch.ones(B, L, dtype=torch.long, device=device),
    }


def _normalize_logits(logits: torch.Tensor, batch_size: int, seq_len: int) -> torch.Tensor:
    """Normalize captured logits to shape [B, L, V].

    mcore's output_layer returns [s, b, v] before the GPTModel-level
    transpose; some wrappers may already return [b, s, v].
    """
    if logits.dim() != 3:
        raise RuntimeError(f"Unexpected logits shape {tuple(logits.shape)}")
    a, b, v = logits.shape
    if a == batch_size and b == seq_len:
        return logits
    if a == seq_len and b == batch_size:
        return logits.transpose(0, 1).contiguous()
    raise RuntimeError(
        f"Captured logits {tuple(logits.shape)} not matching B={batch_size} L={seq_len}"
    )


@torch.no_grad()
def evaluate_condition(
    model,
    mc_model,
    logits_cap: LogitsCapture,
    device,
    windows_per_genome: dict,
    batch_size: int,
    vocab_size: int,
    seq_length: int,
) -> ClassLossAccumulator:
    acc = ClassLossAccumulator(num_classes=len(CLASS_NAMES))
    flat_windows = []
    for genome in GENOMES:
        for w in windows_per_genome.get(genome, []):
            flat_windows.append(w)

    for b0 in range(0, len(flat_windows), batch_size):
        batch = flat_windows[b0 : b0 + batch_size]
        input_ids = torch.tensor(
            np.stack([w["input_ids"] for w in batch]),
            dtype=torch.long,
            device=device,
        )
        classes = np.stack([w["classes"] for w in batch])  # (B, L)

        megatron_batch = _make_batch(input_ids, device)
        logits_cap.logits = None
        _ = model.validation_step(megatron_batch, 0)
        if logits_cap.logits is None:
            raise RuntimeError("output_layer hook did not capture logits")
        logits = _normalize_logits(logits_cap.logits, input_ids.shape[0], seq_length)

        # Causal LM shift: logits[:, :-1] predicts input_ids[:, 1:]
        shift_logits = logits[:, :-1, :].float()
        shift_targets = input_ids[:, 1:]
        losses = F.cross_entropy(
            shift_logits.reshape(-1, vocab_size),
            shift_targets.reshape(-1),
            reduction="none",
        ).reshape(shift_targets.shape)

        target_classes = classes[:, 1:]  # class of the token being predicted

        losses_np = losses.detach().to(torch.float32).cpu().numpy()
        for i in range(losses_np.shape[0]):
            acc.update(losses_np[i], target_classes[i])

    return acc


# -----------------------------------------------------------------------------
# Stats helpers
# -----------------------------------------------------------------------------


def _paired_ttest_stats(
    baseline_acc: ClassLossAccumulator,
    cond_acc: ClassLossAccumulator,
    class_idx: int,
) -> tuple[float, float, int]:
    """
    Pair per-window class means from baseline and condition. Returns
    (mean_diff, t_stat, n_pairs).
    """
    assert len(baseline_acc.per_window) == len(cond_acc.per_window)
    diffs = []
    for b_rec, c_rec in zip(baseline_acc.per_window, cond_acc.per_window):
        if class_idx in b_rec and class_idx in c_rec:
            diffs.append(c_rec[class_idx][0] - b_rec[class_idx][0])
    if len(diffs) < 2:
        return float("nan"), float("nan"), len(diffs)
    diffs_arr = np.asarray(diffs, dtype=np.float64)
    mean = float(diffs_arr.mean())
    std = float(diffs_arr.std(ddof=1))
    n = int(diffs_arr.size)
    t_stat = mean / (std / math.sqrt(n)) if std > 0 else float("nan")
    return mean, t_stat, n


def summarize_condition(
    baseline_acc: ClassLossAccumulator,
    cond_acc: ClassLossAccumulator,
    cds_idx: int,
) -> dict:
    base_mean = baseline_acc.mean_per_class()
    cond_mean = cond_acc.mean_per_class()
    delta = cond_mean - base_mean

    delta_cds = delta[cds_idx] if not np.isnan(delta[cds_idx]) else 0.0

    per_class = {}
    for ci, cname in enumerate(CLASS_NAMES):
        mean_diff, t_stat, n_pairs = _paired_ttest_stats(
            baseline_acc, cond_acc, ci
        )
        per_class[cname] = {
            "baseline_mean_ce": (
                float(base_mean[ci]) if not np.isnan(base_mean[ci]) else None
            ),
            "condition_mean_ce": (
                float(cond_mean[ci]) if not np.isnan(cond_mean[ci]) else None
            ),
            "delta_mean_ce": (
                float(delta[ci]) if not np.isnan(delta[ci]) else None
            ),
            "delta_minus_delta_cds": (
                float(delta[ci] - delta_cds) if not np.isnan(delta[ci]) else None
            ),
            "paired_mean_diff_per_window": (
                None if math.isnan(mean_diff) else mean_diff
            ),
            "paired_t_stat": None if math.isnan(t_stat) else t_stat,
            "paired_n_windows": n_pairs,
            "n_tokens_baseline": int(baseline_acc.n_per_class[ci]),
            "n_tokens_condition": int(cond_acc.n_per_class[ci]),
        }
    return per_class


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------


def load_conditions(path: Path, model_label: str) -> list[dict]:
    with open(path) as f:
        raw = json.load(f)
    all_conds = raw["conditions"] if isinstance(raw, dict) and "conditions" in raw else raw

    conds = []
    for c in all_conds:
        tgt = c.get("model_label")
        if tgt is None or tgt == model_label:
            conds.append(c)
    # Always ensure a baseline (no ablations) is at position 0
    baselines = [c for c in conds if not c.get("ablations")]
    others = [c for c in conds if c.get("ablations")]
    if not baselines:
        baselines = [{"name": "baseline", "ablations": []}]
    return baselines[:1] + others


def main() -> None:
    init_distributed()
    init_parallel_state()

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=str, required=True,
                        help="mcore/NeMo distributed checkpoint directory")
    parser.add_argument("--config", type=str, required=True,
                        help="Model config YAML (e.g. configs/config_100m_moe.yaml)")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    parser.add_argument("--model-label", type=str, required=True, help="e.g. moe_upcycled")
    parser.add_argument("--genomes-dir", type=Path,
                        default=Path("data/reference_genomes/fasta"))
    parser.add_argument("--annotations-dir", type=Path,
                        default=Path("data/reference_genomes/annotations"))
    parser.add_argument("--conditions-json", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--purity-threshold", type=float, default=0.8)
    args = parser.parse_args()

    logging.info("Loading MoE model from %s", args.checkpoint)
    model, tokenizer = load_moe_model(args)
    device = next(model.parameters()).device

    # Unwrap to the underlying Megatron-Core model
    mc_model = model
    while hasattr(mc_model, "module"):
        mc_model = mc_model.module

    num_experts = int(model.config.num_moe_experts)
    num_layers = int(model.config.num_layers)
    # NeMo MixtralConfig does not populate vocab_size; read from output layer weight.
    if hasattr(mc_model, "output_layer") and hasattr(mc_model.output_layer, "weight"):
        vocab_size = int(mc_model.output_layer.weight.shape[0])
    else:
        vocab_size = int(getattr(model.config, "vocab_size", None) or 4096)
    logging.info(
        "Model: %d layers, %d experts, vocab %d",
        num_layers, num_experts, vocab_size,
    )

    n_patched = install_ablation_hooks(mc_model)
    logging.info("Patched gating on %d routers", n_patched)
    if n_patched != num_layers:
        logging.warning(
            "Patched %d != num_layers %d; some layers may not have routers",
            n_patched, num_layers,
        )

    logits_cap, logits_handle = install_logits_hook(mc_model)
    logging.info("Installed logits-capture hook on output_layer")

    # Use a separate HF tokenizer for genome preprocessing (same default as
    # eval_expert_specialization.py)
    ann_tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer, trust_remote_code=True, use_fast=True
    )

    logging.info("Building per-genome windows")
    windows_per_genome = load_all_genomes(
        args.genomes_dir,
        args.annotations_dir,
        ann_tokenizer,
        args.seq_length,
        args.purity_threshold,
    )
    total_windows = sum(len(ws) for ws in windows_per_genome.values())
    total_tokens = sum(
        int((w["classes"] != BOUNDARY_ID).sum())
        for ws in windows_per_genome.values()
        for w in ws
    )
    logging.info(
        "Prepared %d windows / %d non-boundary tokens across %d genomes",
        total_windows, total_tokens, len(windows_per_genome),
    )

    conditions = load_conditions(args.conditions_json, args.model_label)
    logging.info("Running %d conditions", len(conditions))

    results: dict = {
        "model_label": args.model_label,
        "checkpoint": args.checkpoint,
        "config": args.config,
        "seq_length": args.seq_length,
        "purity_threshold": args.purity_threshold,
        "num_experts": num_experts,
        "num_layers": num_layers,
        "num_windows": total_windows,
        "num_tokens": total_tokens,
        "classes": CLASS_NAMES,
        "conditions": [],
    }

    baseline_acc: ClassLossAccumulator | None = None
    cds_idx = CLASS_NAMES.index("CDS")

    try:
        for ci, cond in enumerate(conditions):
            cname = cond.get("name", f"cond_{ci}")
            logging.info(
                "[%d/%d] %s — ablations=%s",
                ci + 1, len(conditions), cname, cond.get("ablations", []),
            )
            set_ablation(cond)
            acc = evaluate_condition(
                model, mc_model, logits_cap, device,
                windows_per_genome, args.batch_size, vocab_size, args.seq_length,
            )
            mean = acc.mean_per_class()
            logging.info(
                "  per-class CE: "
                + ", ".join(
                    f"{CLASS_NAMES[i]}={mean[i]:.4f}" if not np.isnan(mean[i]) else f"{CLASS_NAMES[i]}=nan"
                    for i in range(len(CLASS_NAMES))
                )
            )

            entry: dict = {
                "name": cname,
                "ablations": cond.get("ablations", []),
                "per_class_mean_ce": {
                    CLASS_NAMES[i]: (
                        None if np.isnan(mean[i]) else float(mean[i])
                    )
                    for i in range(len(CLASS_NAMES))
                },
                "per_class_token_counts": {
                    CLASS_NAMES[i]: int(acc.n_per_class[i])
                    for i in range(len(CLASS_NAMES))
                },
            }
            if ci == 0:
                baseline_acc = acc
                entry["is_baseline"] = True
            else:
                assert baseline_acc is not None
                entry["vs_baseline"] = summarize_condition(baseline_acc, acc, cds_idx)

            results["conditions"].append(entry)
    finally:
        logits_handle.remove()

    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output_json, "w") as f:
        json.dump(results, f, indent=2)
    logging.info("Wrote %s", args.output_json)


if __name__ == "__main__":
    main()
