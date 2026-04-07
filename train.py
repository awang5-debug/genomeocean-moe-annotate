#!/usr/bin/env python3
"""
GenomeOcean-MoE Training Script
Train Mixtral-style MoE models for genomic foundation modeling
"""

import argparse
import logging
import os
import types

import torch
import torch.nn.functional as F
from lightning.pytorch import Callback
from lightning.pytorch.callbacks import EarlyStopping
from lightning.pytorch.loggers import TensorBoardLogger, CSVLogger, WandbLogger
from megatron.core.distributed.distributed_data_parallel_config import (
    DistributedDataParallelConfig,
)
from megatron.core.optimizer import OptimizerConfig
from nemo import lightning as nl
from nemo.collections import llm
from nemo.collections.llm.gpt.model.mixtral import MixtralConfig, MixtralModel
from nemo.lightning import NeMoLogger, Trainer
from nemo.lightning.pytorch.callbacks import ModelCheckpoint
from nemo.lightning.pytorch.optim import CosineAnnealingScheduler
from transformers import AutoTokenizer
from omegaconf import OmegaConf
import wandb

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


class ResumeOptimizerSync(Callback):
    """
    Safety net for checkpoint resume:
    1. Sync the optimizer's FP32 master copies with loaded BF16 model weights.
    2. Detect and fix corrupted Adam momentum states from distributed
       checkpoint loading (see _fix_corrupted_adam_states docstring).
    """

    @staticmethod
    def _fix_corrupted_adam_states(opt, rank):
        """
        Detect and zero out corrupted exp_avg states from checkpoint loading.

        Bug: Megatron distributed checkpoint loading sometimes loads incorrect
        data (e.g., initial parameter values = all 1.0) into the exp_avg of
        fused LayerNorm weight parameters. This causes catastrophic Adam
        updates because exp_avg≈1.0 with exp_avg_sq≈0 yields huge ratios.

        Detection: if exp_avg_norm / max(param_norm, 1e-6) > 10, the state
        is almost certainly corrupted (normal ratio is << 1).
        Fix: zero both exp_avg and exp_avg_sq, effectively restarting Adam
        momentum for those specific parameters.
        """
        RATIO_THRESHOLD = 10.0
        total_fixed = 0

        mcore = getattr(opt, "mcore_optimizer", opt)
        chained = getattr(mcore, "chained_optimizers", None)
        subs = chained if chained else [mcore]

        for sub_idx, sub in enumerate(subs):
            fp32_groups = getattr(sub, "fp32_from_float16_groups", None)
            inner_opt = getattr(sub, "optimizer", None)
            if not fp32_groups or not inner_opt or not hasattr(inner_opt, "state"):
                continue

            for gi, fp32_g in enumerate(fp32_groups):
                for pi, fp32_p in enumerate(fp32_g):
                    s = inner_opt.state.get(fp32_p, {})
                    if not s:
                        continue
                    ea = s.get("exp_avg", None)
                    easq = s.get("exp_avg_sq", None)
                    if ea is None:
                        continue

                    param_norm = fp32_p.data.float().norm().item()
                    ea_norm = ea.float().norm().item()
                    ratio = ea_norm / max(param_norm, 1e-6)

                    if ratio > RATIO_THRESHOLD:
                        ea.zero_()
                        if easq is not None:
                            easq.zero_()
                        total_fixed += 1
                        if rank == 0:
                            logging.warning(
                                "  [FIX-EA] sub[%d] group[%d] param[%d] shape=%s: "
                                "CORRUPTED exp_avg (ea_norm=%.4f, param_norm=%.4f, "
                                "ratio=%.1f) — zeroed exp_avg and exp_avg_sq",
                                sub_idx, gi, pi, tuple(fp32_p.shape),
                                ea_norm, param_norm, ratio
                            )

        if rank == 0:
            if total_fixed > 0:
                logging.warning(
                    "  [FIX-EA] Zeroed corrupted Adam states for %d parameters. "
                    "These params will restart momentum from scratch.",
                    total_fixed
                )
            else:
                logging.info("  [FIX-EA] No corrupted Adam states detected.")

    def on_train_start(self, trainer, pl_module):
        rank = trainer.global_rank
        global_step = trainer.global_step

        optim_sources = []
        if trainer.optimizers:
            optim_sources = trainer.optimizers
        elif getattr(trainer, "strategy", None) and getattr(
            trainer.strategy, "optimizers", None
        ):
            optim_sources = trainer.strategy.optimizers
        if not isinstance(optim_sources, list):
            optim_sources = [optim_sources] if optim_sources else []

        if rank == 0:
            logging.info("=" * 60)
            logging.info("ResumeOptimizerSync: global_step=%d", global_step)
            logging.info("=" * 60)

        # 1) Sync FP32 master weights
        synced = False
        def _sync_optimizer(opt):
            if hasattr(opt, "reload_model_params"):
                opt.reload_model_params()
                if rank == 0:
                    logging.info(
                        "  synced FP32 master weights for %s",
                        type(opt).__name__,
                    )
                return True
            return False

        for opt in optim_sources:
            if getattr(opt, "chained_optimizers", None):
                for sub in opt.chained_optimizers:
                    if _sync_optimizer(sub):
                        synced = True
            elif _sync_optimizer(opt):
                synced = True

        if not synced and hasattr(pl_module, "optim"):
            om = pl_module.optim
            if getattr(om, "chained_optimizers", None):
                for sub in om.chained_optimizers:
                    if _sync_optimizer(sub):
                        synced = True
            elif hasattr(om, "optimizer") and _sync_optimizer(om.optimizer):
                synced = True

        # 2) Fix corrupted Adam states (exp_avg loaded as all-1.0)
        if global_step > 0:
            for opt in optim_sources:
                self._fix_corrupted_adam_states(opt, rank)

        # 3) Summary
        if rank == 0:
            if synced:
                logging.info("ResumeOptimizerSync: done (step=%d).", global_step)
            else:
                logging.warning(
                    "ResumeOptimizerSync: no Megatron optimizer with "
                    "reload_model_params() found."
                )

        if torch.distributed.is_initialized():
            torch.distributed.barrier()


class DistributedCheckpointLoader(Callback):
    """
    Callback to load weights from a Megatron-Core distributed checkpoint
    (saved by upcycle.py via dist_checkpointing.save()).

    This is the CORRECT loader for upcycled checkpoints because:
    - upcycle.py saves in Megatron distributed format (.distcp files)
    - dist_checkpointing.load() handles TP/PP/EP resharding automatically
    - No manual sharding logic needed (unlike monolithic .pt loading)

    NOT suitable for:
    - NeMo Lightning checkpoints (use strategy.restore_config)
    """

    def __init__(self, ckpt_dir):
        """
        Args:
            ckpt_dir: Path to the distributed checkpoint directory,
                      e.g. .../upcycled_100m_mcore/iter_0000001
        """
        self.ckpt_dir = ckpt_dir

    def on_train_start(self, trainer, pl_module):
        import torch
        from megatron.core import dist_checkpointing

        rank = trainer.global_rank

        if rank == 0:
            logging.info(f"DistributedCheckpointLoader: Loading from {self.ckpt_dir}")

        # ── 1. Get the inner Megatron-Core model ──────────────────────────
        # By on_train_start the model is wrapped: LightningModule -> DDP -> GPTModel
        # DDP adds a "module." prefix to all keys. We must unwrap ALL layers
        # to reach the bare MC model whose sharded_state_dict() keys match the
        # checkpoint (saved without any wrapper prefix).
        mc_model = pl_module
        while hasattr(mc_model, 'module'):
            mc_model = mc_model.module

        if not hasattr(mc_model, 'sharded_state_dict'):
            raise RuntimeError(
                "Cannot find sharded_state_dict() on the unwrapped model. "
                "Ensure you are using a Megatron-Core backed NeMo model."
            )

        if rank == 0:
            logging.info(f"  Unwrapped model type: {type(mc_model).__name__}")

        # ── 2. Build sharded state dict (describes expected tensor layout) ─
        # prefix='' matches what upcycle.py used when saving
        sharded_state_dict = mc_model.sharded_state_dict(prefix='')

        if rank == 0:
            logging.info(
                f"  Model sharded_state_dict has {len(sharded_state_dict)} entries"
            )

        # ── 3. Load checkpoint ────────────────────────────────────────────
        # dist_checkpointing.load() reads .distcp shard files,
        # reshards for the current TP/PP/EP, and returns regular tensors.
        loaded_sd = dist_checkpointing.load(sharded_state_dict, self.ckpt_dir)

        if rank == 0:
            logging.info(
                f"  dist_checkpointing.load() returned {len(loaded_sd)} keys"
            )

        # ── 4. Apply loaded weights to the model ─────────────────────────
        # build a name→param map for the MC model (same prefix='' namespace)
        param_map = dict(mc_model.named_parameters())
        buf_map = dict(mc_model.named_buffers())

        loaded_count = 0
        skipped = []
        with torch.no_grad():
            for key, tensor in loaded_sd.items():
                if key in param_map:
                    if param_map[key].shape == tensor.shape:
                        param_map[key].copy_(tensor)
                        loaded_count += 1
                    else:
                        skipped.append(
                            f"{key} (shape mismatch: model {param_map[key].shape} vs ckpt {tensor.shape})"
                        )
                elif key in buf_map:
                    if buf_map[key].shape == tensor.shape:
                        buf_map[key].copy_(tensor)
                        loaded_count += 1
                    else:
                        skipped.append(
                            f"{key} (buffer shape mismatch: model {buf_map[key].shape} vs ckpt {tensor.shape})"
                        )
                # Keys that are neither params nor buffers (e.g. _extra_state)
                # are silently ignored.

        if rank == 0:
            logging.info(f"  Successfully copied {loaded_count} tensors into the model.")
            if skipped:
                logging.warning(f"  Skipped {len(skipped)} tensors:")
                for s in skipped[:10]:
                    logging.warning(f"    - {s}")

            # ── 5. Quick verification ─────────────────────────────────────
            critical_samples = [
                "embedding.word_embeddings.weight",
                "decoder.layers.0.self_attention.linear_qkv.weight",
                "decoder.layers.0.mlp.experts.local_experts.0.linear_fc1.weight",
            ]
            logging.info(f"{'='*30} WEIGHT VERIFICATION {'='*30}")
            for k in critical_samples:
                if k in param_map:
                    p = param_map[k]
                    logging.info(
                        f"  {k:<55} | Mean: {p.data.mean().item():8.6f} "
                        f"| Std: {p.data.std().item():8.6f}"
                    )
                else:
                    logging.warning(f"  Verification key NOT FOUND: {k}")
            logging.info("=" * 81)

        # ── 6. Sync optimizer FP32 master weights ─────────────────────────
        # Megatron-Core's mixed-precision optimizer maintains FP32 master copies
        # of all parameters. These copies are initialized from the model's random
        # weights *before* this callback fires. Without this sync, the first
        # optimizer.step() would overwrite our loaded BF16 weights with the
        # stale random FP32 master weights, collapsing loss to ln(vocab_size).
        # Use public API reload_model_params() (works for Float16, Distributed, Chained).
        def _sync_megatron_optimizer(opt):
            if hasattr(opt, "reload_model_params"):
                opt.reload_model_params()
                if rank == 0:
                    logging.info(
                        f"  Synced FP32 master weights for {type(opt).__name__}"
                    )
                return True
            return False

        synced = False
        optim_sources = []
        if trainer.optimizers:
            optim_sources = trainer.optimizers
        elif getattr(trainer, "strategy", None) and getattr(trainer.strategy, "optimizers", None):
            optim_sources = trainer.strategy.optimizers
        if not isinstance(optim_sources, list):
            optim_sources = [optim_sources] if optim_sources else []
        for opt in optim_sources:
            if getattr(opt, "chained_optimizers", None):
                for sub in opt.chained_optimizers:
                    if _sync_megatron_optimizer(sub):
                        synced = True
            else:
                if _sync_megatron_optimizer(opt):
                    synced = True
        if not synced and hasattr(pl_module, "optim"):
            # NeMo may store optimizer on the module; strategy might not expose it yet.
            om = pl_module.optim
            if getattr(om, "chained_optimizers", None):
                for sub in om.chained_optimizers:
                    if _sync_megatron_optimizer(sub):
                        synced = True
            elif hasattr(om, "optimizer") and _sync_megatron_optimizer(om.optimizer):
                synced = True
        if rank == 0 and not synced:
            logging.warning(
                "  No Megatron optimizer with reload_model_params() found. "
                "FP32 master weights may be stale; loss may jump at step 1."
            )

        # ── 7. Cleanup & sync ─────────────────────────────────────────────
        del loaded_sd
        import gc
        gc.collect()

        if torch.distributed.is_initialized():
            torch.distributed.barrier()
            if rank == 0:
                logging.info("✓ Distributed checkpoint loaded & synchronized across all ranks")


def compute_optimal_parallelism(
    hidden_size: int,
    ffn_hidden_size: int,
    num_layers: int,
    num_experts: int,
    num_attention_heads: int,
    seq_length: int,
    total_gpus: int,
    gpu_memory_gb: float = 80.0,
) -> dict:
    """
    Compute optimal TP, PP, EP for MoE training on A100 80GB GPUs.
    
    Strategy (priority order):
    1. TP: Minimum needed to fit attention heads and reduce per-GPU memory
    2. PP: Distribute layers to stay within memory budget
    3. EP: Use remaining GPUs for expert parallelism (up to num_experts)
    4. DP: Any leftover becomes data parallelism
    
    Returns:
        dict with keys: tensor_parallel, pipeline_parallel, expert_parallel, data_parallel
    """
    import math
    
    # Memory heuristics for bf16 training on A100 80GB
    # Target: keep total per-GPU memory under 70GB (leave 10GB headroom)
    target_memory_gb = gpu_memory_gb * 0.875  # 70GB for 80GB GPUs
    
    # Estimate model parameters (for MoE with all layers as MoE)
    # Per layer: attention (4 * H^2) + MoE FFN (num_experts * 3 * H * FFN_H)
    # The "3" accounts for gate, up, and down projections in GLU-style FFN
    params_per_layer = 4 * hidden_size * hidden_size + num_experts * 3 * hidden_size * ffn_hidden_size
    total_params = num_layers * params_per_layer
    
    # Memory per parameter in bf16 training:
    # - weights: 2 bytes (bf16)
    # - gradients: 2 bytes (bf16) 
    # - optimizer states: 8 bytes (Adam: fp32 weights + momentum + variance)
    bytes_per_param = 2 + 2 + 8  # 12 bytes total with optimizer
    
    total_weight_memory_gb = total_params * bytes_per_param / 1e9
    
    logging.info(f"Estimated total model memory: {total_weight_memory_gb:.1f} GB")
    logging.info(f"Total GPUs available: {total_gpus}")
    
    # Step 1: Determine minimum TP based on model size
    # Large hidden sizes need more TP to distribute attention heads
    if hidden_size > 6000:  # ~112B model (pilot2)
        min_tp = 4
    elif hidden_size > 4000:
        min_tp = 4
    elif hidden_size > 2000:  # ~8x4B model (pilot1)
        min_tp = 2
    else:
        min_tp = 1
    
    # Ensure TP divides attention heads evenly
    for tp in [min_tp, min_tp * 2, min_tp // 2]:
        if tp >= 1 and num_attention_heads % tp == 0:
            min_tp = tp
            break
    
    # Step 2: Determine PP based on memory per GPU
    # With TP, each GPU handles 1/TP of each layer
    memory_per_gpu_tp_only = total_weight_memory_gb / min_tp
    
    if memory_per_gpu_tp_only > target_memory_gb:
        # Need pipeline parallelism to further reduce per-GPU memory
        min_pp = math.ceil(memory_per_gpu_tp_only / target_memory_gb)
        # Round up to power of 2 for efficiency
        min_pp = 2 ** math.ceil(math.log2(min_pp))
        # Ensure PP divides layers
        while num_layers % min_pp != 0 and min_pp < num_layers:
            min_pp += 1
    else:
        min_pp = 1
    
    # Cap PP at reasonable values
    min_pp = min(min_pp, 4, num_layers)
    
    # Step 3: Calculate model parallel size and remaining GPUs for EP
    model_parallel_size = min_tp * min_pp
    
    if total_gpus < model_parallel_size:
        # Not enough GPUs - use what we have
        logging.warning(
            f"Requested configuration needs {model_parallel_size} GPUs but only {total_gpus} available. "
            f"Reducing parallelism."
        )
        if total_gpus >= 4:
            min_tp = 2
            min_pp = 2
        elif total_gpus >= 2:
            min_tp = 2
            min_pp = 1
        else:
            min_tp = 1
            min_pp = 1
        model_parallel_size = min_tp * min_pp
    
    # Remaining GPUs can be used for expert parallelism
    remaining_gpus = total_gpus // model_parallel_size
    
    # EP should not exceed number of experts
    expert_parallel = min(remaining_gpus, num_experts)
    # EP should divide num_experts evenly for balanced distribution
    while num_experts % expert_parallel != 0 and expert_parallel > 1:
        expert_parallel -= 1
    
    # Data parallelism uses any remaining GPUs
    total_model_ep_size = model_parallel_size * expert_parallel
    data_parallel = max(1, total_gpus // total_model_ep_size)
    
    # Validate: TP * PP * EP * DP should equal or be close to total_gpus
    used_gpus = min_tp * min_pp * expert_parallel * data_parallel
    
    result = {
        "tensor_parallel": min_tp,
        "pipeline_parallel": min_pp,
        "expert_parallel": expert_parallel,
        "data_parallel": data_parallel,
        "used_gpus": used_gpus,
    }
    
    logging.info(
        f"Auto-configured parallelism: TP={min_tp}, PP={min_pp}, EP={expert_parallel}, "
        f"DP={data_parallel} (using {used_gpus}/{total_gpus} GPUs)"
    )
    
    if used_gpus < total_gpus:
        logging.warning(
            f"Only using {used_gpus} of {total_gpus} GPUs due to divisibility constraints. "
            f"Consider adjusting --num-nodes or --devices."
        )
    
    return result


def find_latest_checkpoint(ckpt_dir: str) -> str | None:
    """Find the most recent VALID checkpoint directory or .ckpt file.
    
    A directory checkpoint is valid only if it has a weights/ subdirectory
    containing actual .distcp shard files (not just metadata).
    This filters out partially-saved checkpoints from I/O errors.
    """
    if not ckpt_dir or not os.path.isdir(ckpt_dir):
        return None

    last_ckpt = os.path.join(ckpt_dir, "last.ckpt")
    if os.path.exists(last_ckpt):
        return os.path.realpath(last_ckpt)

    candidates = []
    for entry in os.scandir(ckpt_dir):
        if entry.is_dir():
            weights_dir = os.path.join(entry.path, "weights")
            if os.path.isdir(weights_dir):
                # Check that weights/ actually has .distcp shard files
                # (not just metadata — a partial save from I/O error may have
                # the directory but no actual weight files)
                has_metadata = (
                    os.path.exists(os.path.join(weights_dir, "metadata.json"))
                    or os.path.exists(os.path.join(weights_dir, "common.pt"))
                )
                has_shards = any(
                    f.endswith(".distcp") for f in os.listdir(weights_dir)
                )
                if has_metadata and has_shards:
                    candidates.append(entry.path)
                elif has_metadata and not has_shards:
                    logging.warning(
                        f"Skipping incomplete checkpoint (no .distcp files): {entry.path}"
                    )
        elif entry.is_file() and entry.name.endswith(".ckpt"):
            candidates.append(entry.path)

    if not candidates:
        return None

    best = max(candidates, key=os.path.getmtime)
    logging.info(f"Found {len(candidates)} valid checkpoints, selected: {best}")
    return best


def checkpoint_has_optimizer_state(ckpt_path: str) -> bool:
    """Best-effort check for optimizer state presence in a checkpoint."""
    try:
        if os.path.isdir(ckpt_path):
            weights_dir = os.path.join(ckpt_path, "weights")
            common_pt = os.path.join(weights_dir, "common.pt")
            if os.path.exists(common_pt):
                ckpt = torch.load(common_pt, map_location="cpu")
                opt_state = ckpt.get("optimizer_states")
                if opt_state:
                    return True
                # Fallback: look for any optimizer-related keys.
                if any("optim" in key for key in ckpt.keys()):
                    return True
            if os.path.isdir(weights_dir):
                for name in os.listdir(weights_dir):
                    if "optim" in name:
                        return True
        elif os.path.isfile(ckpt_path) and ckpt_path.endswith(".ckpt"):
            ckpt = torch.load(ckpt_path, map_location="cpu")
            opt_state = ckpt.get("optimizer_states")
            if opt_state:
                return True
    except Exception as exc:
        logging.warning("Optimizer state check failed for %s: %s", ckpt_path, exc)
    return False


def main():
    parser = argparse.ArgumentParser(description="Train GenomeOcean-MoE models")

    # Configuration
    parser.add_argument(
        "--config-path",
        type=str,
        required=True,
        help="Path to YAML configuration file",
    )

    # Pilot/Stage info (for logging/saving)
    parser.add_argument(
        "--pilot",
        type=str,
        required=True,
        help="Pilot study name (for logging and checkpoint directory naming)",
    )
    parser.add_argument(
        "--stage",
        type=str,
        default="stage1",
        choices=["stage1", "stage2", "stage3"],
        help="Training stage",
    )

    # Data
    parser.add_argument(
        "--data-path",
        type=str,
        required=True,
        help="Path to preprocessed data directory",
    )
    parser.add_argument(
        "--tokenizer-model",
        type=str,
        default="DOEJGI/GenomeOcean-4B",
        help="HuggingFace model to load tokenizer from",
    )

    # Training parameters overrides
    parser.add_argument("--max-steps", type=int, default=None, help="Override max_steps from config")
    parser.add_argument("--num-nodes", type=int, default=1)
    parser.add_argument("--devices", type=int, default=4)

    # Optimizer overrides
    parser.add_argument(
        "--disable-distributed-optimizer",
        action="store_true",
        help="Force-disable distributed optimizer even when data parallel size > 1",
    )
    parser.add_argument(
        "--force-optimizer-cpu-offload",
        action="store_true",
        help="Force optimizer state offload to CPU regardless of distributed optimizer setting",
    )
    parser.add_argument(
        "--dp-sharding-strategy",
        type=str,
        default="auto",
        choices=["auto", "no_shard", "optim", "optim_grads", "optim_grads_params"],
        help="Override Megatron-Core data-parallel sharding strategy when using the distributed optimizer",
    )

    # Checkpointing
    parser.add_argument("--save-dir", type=str, default="./checkpoints")
    parser.add_argument("--save-interval", type=int, default=1000)
    parser.add_argument("--disable-checkpointing", action="store_true", 
                        help="Disable checkpoint saving (useful for testing to avoid OOM)")
    parser.add_argument("--resume", action="store_true",
                        help="Resume training from last checkpoint in save_dir/{pilot}/{stage}")
    parser.add_argument("--init-from", type=str, default=None,
                        help="Initialize model weights from a checkpoint (for upcycling or transfer learning)")

    # Batch sizes
    parser.add_argument("--global-batch-size", type=int, default=64)
    parser.add_argument("--micro-batch-size", type=int, default=1)

    # Parallelism overrides
    parser.add_argument("--tensor-parallel", type=int, default=1)
    parser.add_argument("--pipeline-parallel", type=int, default=1)
    parser.add_argument("--expert-parallel", type=int, default=1)
    parser.add_argument("--sequence-parallel", action="store_true")

    parser.add_argument("--limit-val-batches", type=int, default=50, help="Limit number of validation batches (0 to disable)")
    parser.add_argument("--val-check-interval", type=int, default=None, help="Validation check interval in steps (defaults to save-interval)")

    parser.add_argument("--warmup-steps", type=int, default=None, help="Number of warmup steps")
    parser.add_argument("--lr", type=float, default=None,
        help="Override peak learning rate from config (e.g. 5e-5 for upcycled models)")
    parser.add_argument(
        "--early-stopping-patience", type=int, default=0,
        help="Stop training if val_loss doesn't improve for N validation checks. 0 = disabled."
    )
    
    # Logging
    parser.add_argument("--wandb-project", type=str, default=None, help="WandB project name")
    parser.add_argument("--wandb-entity", type=str, default=None, help="WandB entity name")
    
    args = parser.parse_args()

    # Load configuration
    logging.info(f"Loading configuration from: {args.config_path}")
    yaml_conf = OmegaConf.load(args.config_path)
    
    # Basic parameters - using MixtralConfig for MoE models
    if "model" in yaml_conf:
        model_conf = yaml_conf.model
    else:
        model_conf = yaml_conf
    
    # -------------------------------------------------
    # CONFIG OVERRIDES (Stage-specific)
    # -------------------------------------------------
    # We explicitly override sequence length and position embeddings here
    # to ensure they are consistent across model and dataset.
    final_seq_length = model_conf.get("seq_length", 32768)
    final_max_position_embeddings = model_conf.get("max_position_embeddings", 32768)

    if args.stage == "stage1":
        logging.info("Applying Stage 1 overrides: seq_length=1024")
        final_seq_length = 1024
        final_max_position_embeddings = 1024
    elif args.stage == "stage2":
        logging.info("Applying Stage 2 overrides: seq_length=10240")
        final_seq_length = 10240
        final_max_position_embeddings = 10240
    
    # Basic parameters - using MixtralConfig for MoE models
    # Note: MixtralConfig uses all-MoE layers by default (no moe_layer_indices support)
    cfg = MixtralConfig(
        num_layers=model_conf.num_layers,
        hidden_size=model_conf.hidden_size,
        ffn_hidden_size=model_conf.ffn_hidden_size,
        num_attention_heads=model_conf.num_attention_heads,
        num_query_groups=model_conf.num_query_groups,
        seq_length=final_seq_length,
        max_position_embeddings=final_max_position_embeddings,
        
        # MoE parameters
        num_moe_experts=model_conf.get("num_moe_experts", 8),
        moe_router_topk=model_conf.get("moe_router_topk", 2),
        moe_router_load_balancing_type=model_conf.get("moe_router_load_balancing_type", "aux_loss"),
        moe_aux_loss_coeff=model_conf.get("moe_aux_loss_coeff", 0.01),
        # Megatron requires this when topk=1 (Dense baseline as 1-expert MoE)
        moe_router_pre_softmax=model_conf.get("moe_router_pre_softmax", model_conf.get("moe_router_topk", 2) == 1),
        
        # Standard parameters
        activation_func=F.silu,
        normalization=model_conf.get("normalization", "RMSNorm"),
        layernorm_epsilon=model_conf.get("layernorm_epsilon", 1e-5),
        gated_linear_unit=model_conf.get("gated_linear_unit", True),
        position_embedding_type="rope",
        rotary_base=model_conf.get("rotary_base", 1000000.0),
        rotary_percent=1.0,
        init_method_std=0.02,
        attention_dropout=0.0,
        hidden_dropout=0.0,
        add_bias_linear=False,
        share_embeddings_and_output_weights=False,
    )
    # Ensure Megatron requirement when topk=1 (in case config was not forwarded)
    if getattr(cfg, "moe_router_topk", 2) == 1:
        setattr(cfg, "moe_router_pre_softmax", True)

    # -------------------------------------------------
    # 1) Activation recomputation (checkpointing)
    # -------------------------------------------------
    # Enable activation checkpointing to reduce memory usage
    cfg.activations_checkpoint_granularity = "selective"
    cfg.activations_checkpoint_method = "uniform"
    cfg.activations_checkpoint_num_layers = 1
    
    # NOTE: Expert CPU offloading is not natively supported in NeMo's MistralConfig.
    # Memory optimizations rely on:
    # - Activation checkpointing (above)
    # - CPU optimizer offloading (via optimizer_cpu_offload flag)
    # - Gradient/param sharding (via distributed optimizer)

    # -------------------------------------------------
    # 2) Parallelism configuration (auto or manual)
    # -------------------------------------------------
    total_gpus = args.num_nodes * args.devices
    
    # Check if user provided explicit parallelism overrides
    user_override_tp = args.tensor_parallel > 1
    user_override_pp = args.pipeline_parallel > 1  
    user_override_ep = args.expert_parallel > 1
    
    if user_override_tp or user_override_pp or user_override_ep:
        # User provided explicit values - use them
        tensor_parallel = args.tensor_parallel if user_override_tp else 1
        pipeline_parallel = args.pipeline_parallel if user_override_pp else 1
        expert_parallel = args.expert_parallel if user_override_ep else 1
        
        # Auto-fill EP if not specified but we have extra GPUs
        if not user_override_ep:
                pipeline_gpus = tensor_parallel * pipeline_parallel
                if total_gpus > pipeline_gpus:
                    expert_parallel = min(cfg.num_moe_experts, total_gpus // pipeline_gpus)
        
        logging.info(f"Using user-specified parallelism: TP={tensor_parallel}, PP={pipeline_parallel}, EP={expert_parallel}")
    else:
        # Auto-configure parallelism based on model size and GPU count
        parallelism = compute_optimal_parallelism(
            hidden_size=model_conf.hidden_size,
            ffn_hidden_size=model_conf.ffn_hidden_size,
            num_layers=model_conf.num_layers,
            num_experts=model_conf.get("num_moe_experts", 8),
            num_attention_heads=model_conf.num_attention_heads,
            seq_length=model_conf.get("seq_length", model_conf.max_position_embeddings),
            total_gpus=total_gpus,
            gpu_memory_gb=80.0,  # A100 HBM 80GB
        )
        tensor_parallel = parallelism["tensor_parallel"]
        pipeline_parallel = parallelism["pipeline_parallel"]
        expert_parallel = parallelism["expert_parallel"]

    logging.info(f"Final parallelism - TP: {tensor_parallel}, PP: {pipeline_parallel}, EP: {expert_parallel}")

    # Setup optimizer
    # Load from config or use defaults, allowing overrides
    if args.lr is not None:
        learning_rate = args.lr
    elif "optimizer" in yaml_conf:
        learning_rate = yaml_conf.optimizer.get("lr", 4e-4)
    else:
        learning_rate = {
            "stage1": 4e-4,
            "stage2": 3e-4,
            "stage3": 1e-5,
        }.get(args.stage, 1e-4)
    
    logging.info(f"Learning rate: {learning_rate}")

    # Determine if we have data parallelism
    # NOTE: Data parallelism is total_gpus / (TP * PP * EP)
    model_parallel_world_size = max(1, tensor_parallel * pipeline_parallel * expert_parallel)
    data_parallel_size = max(1, total_gpus // model_parallel_world_size)

    use_dist_opt = data_parallel_size > 1 and not args.disable_distributed_optimizer
    if use_dist_opt:
        logging.info(
            "Data Parallel size is %s, using distributed optimizer.", data_parallel_size
        )
    else:
        logging.info("Data Parallel size is %s, using local optimizer.", data_parallel_size)

    cpu_offload = args.force_optimizer_cpu_offload
    
    sharding_strategy = "no_shard"
    overlap_param_gather = False
    overlap_grad_reduce = False
    
    if use_dist_opt:
        if args.dp_sharding_strategy != "auto":
            sharding_strategy = args.dp_sharding_strategy
        elif args.pilot == "pilot2":
            sharding_strategy = "optim_grads"

        if sharding_strategy != "no_shard" and not cpu_offload:
            overlap_param_gather = True
            overlap_grad_reduce = True

    # Read weight_decay from config (default 0.1, standard for LLM training)
    if "optimizer" in yaml_conf:
        weight_decay = yaml_conf.optimizer.get("weight_decay", 0.1)
    else:
        weight_decay = 0.1
    logging.info(f"Weight decay: {weight_decay}")

    optimizer_config = OptimizerConfig(
        optimizer="adam",
        lr=learning_rate,
        weight_decay=weight_decay,
        adam_beta1=0.9,
        adam_beta2=0.95,
        use_distributed_optimizer=use_dist_opt,
        clip_grad=1.0,
        optimizer_cpu_offload=cpu_offload,
        optimizer_offload_fraction=1.0 if cpu_offload else 0.0,
        overlap_param_gather=overlap_param_gather,
        overlap_param_gather_with_optimizer_step=overlap_param_gather,
        bf16=True,
    )

    optimizer_config.params_dtype = torch.bfloat16
    optimizer_config.main_params_dtype = torch.float32
    optimizer_config.main_grads_dtype = torch.float32

    if use_dist_opt:
        optimizer_config.data_parallel_sharding_strategy = sharding_strategy
        optimizer_config.outer_dp_sharding_strategy = sharding_strategy

    # Setup scheduler
    max_steps = args.max_steps if args.max_steps is not None else 1000  # Default when not provided
    
    # Determine warmup steps
    if args.warmup_steps is not None:
        warmup_steps = args.warmup_steps
    elif "optimizer" in yaml_conf and "warmup_steps" in yaml_conf.optimizer:
        warmup_steps = yaml_conf.optimizer.warmup_steps
    else:
        warmup_steps = 500 # Default
        
    logging.info(f"Scheduler config: max_steps={max_steps}, warmup_steps={warmup_steps}")
    
    scheduler = CosineAnnealingScheduler(
        max_steps=max_steps,
        warmup_steps=warmup_steps,
        constant_steps=0,  # NeMo defaults to 80000; must be 0 for proper cosine decay
        min_lr=learning_rate * 0.1,
    )

    optimizer_module = nl.MegatronOptimizerModule(
        config=optimizer_config,
        lr_scheduler=scheduler,
    )

    # Create model using MixtralModel for MoE
    model = MixtralModel(cfg, optim=optimizer_module)

    # Load tokenizer from HuggingFace
    logging.info(f"Loading tokenizer from: {args.tokenizer_model}")
    tokenizer = AutoTokenizer.from_pretrained(
        args.tokenizer_model,
        trust_remote_code=True,
        use_fast=True,
    )
    tokenizer.unique_identifiers = []
    tokenizer.eod = tokenizer.eos_token_id
    model.tokenizer = tokenizer

    # Setup data
    seq_length = cfg.seq_length
    data = llm.PreTrainingDataModule(
        paths={
            "train": [args.data_path],
            "validation": [args.data_path],
            "test": [args.data_path],
        },
        seq_length=seq_length,
        micro_batch_size=args.micro_batch_size,
        global_batch_size=args.global_batch_size,
        seed=42,
        tokenizer=tokenizer,
        num_workers=4,
        reset_position_ids=True,
        reset_attention_mask=True,
        eod_mask_loss=True,
        create_attention_mask=True,
    )
    # Setup strategy
    ddp_config = DistributedDataParallelConfig(
        grad_reduce_in_fp32=False,
        overlap_grad_reduce=overlap_grad_reduce,
        overlap_param_gather=overlap_param_gather,
        use_distributed_optimizer=use_dist_opt,
        data_parallel_sharding_strategy=sharding_strategy,
        outer_dp_sharding_strategy=sharding_strategy,
    )

    if cpu_offload:
        ddp_config.overlap_grad_reduce = False
        ddp_config.overlap_param_gather = False

    load_optimizer_states = args.resume
    if args.resume:
        logging.info("Resume requested: optimizer/scheduler states will be loaded from checkpoint.")

    strategy = nl.MegatronStrategy(
        tensor_model_parallel_size=tensor_parallel,
        pipeline_model_parallel_size=pipeline_parallel,
        expert_model_parallel_size=expert_parallel,
        virtual_pipeline_model_parallel_size=None,
        sequence_parallel=args.sequence_parallel,
        ddp=ddp_config,
        store_optimizer_states=not cpu_offload,
        ckpt_load_strictness=False,  # Allow loading checkpoints with schema differences
        ckpt_load_optimizer=load_optimizer_states,  # Load optimizer/scheduler state when resuming
    )

    precision_plugin = nl.MegatronMixedPrecision(
        precision="bf16-mixed",
        grad_reduce_in_fp32=False,
    )

    # Setup logger and callbacks
    # IMPORTANT: Even with --disable-checkpointing, we still need a ModelCheckpoint callback
    # to enable checkpoint LOADING (resumption). We just configure it to not SAVE new checkpoints.
    # Explicitly set checkpoint path to output/{pilot}/{stage}/ to avoid 'checkpoints' subdir
    ckpt_save_path = os.path.join(args.save_dir, args.pilot, args.stage)

    if args.disable_checkpointing:
        logging.info("=" * 80)
        logging.info("CHECKPOINT SAVING DISABLED - No new checkpoints will be saved")
        logging.info("However, checkpoint LOADING (resumption) is still enabled")
        logging.info("This is useful for testing to avoid OOM during checkpoint saving")
        logging.info("=" * 80)
        checkpoint_callback = ModelCheckpoint(
            save_top_k=0,  # Don't save any new checkpoints
            dirpath=ckpt_save_path, # Explicitly set path to ensure resumption works
            # Don't specify dirpath - let NeMo use default (checkpoints/ subdirectory)
            # This ensures checkpoint discovery works correctly with resume_if_exists=True
        )
    else:
        checkpoint_callback = ModelCheckpoint(
            dirpath=ckpt_save_path, 
            filename="step-{step}",
            save_last=True,
            every_n_train_steps=args.save_interval,
            save_top_k = 3,
            save_weights_only=False,  # Save full checkpoint (weights + optimizer + scheduler)
            save_on_train_epoch_end=False,
        )

    # Safe checkpoint loading for both cases
    original_on_train_start = checkpoint_callback.on_train_start

    def safe_on_train_start(self, trainer, pl_module, *args, **kwargs):
        try:
            return original_on_train_start(trainer, pl_module, *args, **kwargs)
        except FileNotFoundError as exc:
            logging.warning("Skipping missing unfinished checkpoint during startup: %s", exc)

    checkpoint_callback.on_train_start = types.MethodType(
        safe_on_train_start, checkpoint_callback
    )

    tensorboard_logger = TensorBoardLogger(save_dir=args.save_dir)
    csv_logger = CSVLogger(save_dir=args.save_dir, name=args.pilot, version=args.stage)
    
    wandb_logger = None
    if args.wandb_project:
        # Explicit login to handle no-tty environments more gracefully
        if os.environ.get("WANDB_API_KEY"):
            logging.info("WANDB_API_KEY found, logging in...")
            wandb.login(key=os.environ.get("WANDB_API_KEY"))

        wandb_logger = WandbLogger(
            project=args.wandb_project,
            entity=args.wandb_entity,
            name=f"{args.pilot}-{args.stage}",
            save_dir=args.save_dir
        )

    nemo_logger = NeMoLogger(
        log_dir=ckpt_save_path,
        name=args.pilot,
        version=args.stage,
        ckpt=checkpoint_callback,
        tensorboard=tensorboard_logger,
        wandb=wandb_logger,
        update_logger_directory=False,
    )

    # Add CSV logger to the list of loggers for the trainer
    # NeMoLogger is a primary logger, but we can pass a list to Trainer
    trainer_loggers = [nemo_logger, csv_logger]

    # =========================================================================
    # CHECKPOINT LOADING PREPARATION
    # =========================================================================
    extra_callbacks = []
    ckpt_path = None
    resume_from_checkpoint = False

    # Early stopping: halt training if val_loss stops improving
    if args.early_stopping_patience > 0:
        early_stop_cb = EarlyStopping(
            monitor="val_loss",
            patience=args.early_stopping_patience,
            mode="min",
            verbose=True,
        )
        extra_callbacks.append(early_stop_cb)
        logging.info(
            f"Early stopping enabled: patience={args.early_stopping_patience} validation checks "
            f"(= {args.early_stopping_patience * args.save_interval} steps)"
        )
    
    if args.resume:
        # Resume: find latest checkpoint under save_dir/pilot/stage and pass to trainer.fit(ckpt_path=...).
        # First job: do not pass --resume. Subsequent jobs: pass --resume and same save_dir/pilot/stage.
        resume_from_checkpoint = True
        ckpt_dir = f"{args.save_dir}/{args.pilot}/{args.stage}"
        logging.info(f"Will attempt to resume from checkpoint in: {ckpt_dir}")
        logging.info(
            "Resume flow: first job = no --resume; next jobs = --resume with same save_dir/pilot/stage."
        )
        extra_callbacks.append(ResumeOptimizerSync())
    elif args.init_from:
        logging.info(f"Using initial weights from: {args.init_from}")
        extra_callbacks.append(DistributedCheckpointLoader(args.init_from))

    # Setup trainer
    trainer = Trainer(
        devices=args.devices,
        num_nodes=args.num_nodes,
        max_steps=max_steps,
        strategy=strategy,
        plugins=precision_plugin,
        logger=trainer_loggers,
        log_every_n_steps=10,
        val_check_interval=args.val_check_interval or args.save_interval,
        limit_val_batches=args.limit_val_batches,
        callbacks=extra_callbacks,
    )

    # Avoid failing resume when checkpoint lacks optimizer states.
    original_restore_optim = trainer._checkpoint_connector.restore_optimizers_and_schedulers

    def safe_restore_optimizers():
        """Wrapper to safely restore optimizer/scheduler, handling missing states."""
        try:
            # Access the loaded checkpoint from the connector's internal state
            checkpoint = trainer._checkpoint_connector._loaded_checkpoint
            if checkpoint and isinstance(checkpoint, dict):
                has_optimizer = bool(checkpoint.get("optimizer_states") or checkpoint.get("optimizer"))
                if not has_optimizer:
                    logging.warning(
                        "Checkpoint has no optimizer state; skipping optimizer/scheduler restore."
                    )
                    return
            # Call original method (it takes no arguments - accesses checkpoint from self)
            return original_restore_optim()
        except Exception as exc:
            logging.warning(f"Failed to restore optimizer/scheduler state: {exc}")

    trainer._checkpoint_connector.restore_optimizers_and_schedulers = safe_restore_optimizers

    # =========================================================================
    # CHECKPOINT RESUMPTION LOGIC
    # =========================================================================
    # NeMo has TWO resume mechanisms that can CONFLICT:
    # 1. nemo_logger.setup(resume_if_exists=True) - NeMo's auto-discovery
    # 2. trainer.fit(ckpt_path=...) - explicit path passing
    #
    # When both are used, NeMo's auto-discovery OVERRIDES the explicit path.
    # We must use ONE or the OTHER, not both.
    #
    # Strategy:
    # - If we find an explicit checkpoint, use trainer.fit(ckpt_path=...) with resume_if_exists=False
    # - If no explicit checkpoint found, rely on NeMo's auto-discovery with resume_if_exists=True
    # =========================================================================
    
    explicit_ckpt_path = None
    use_nemo_auto_resume = False

    if resume_from_checkpoint:
        explicit_ckpt_path = find_latest_checkpoint(ckpt_save_path)
        if explicit_ckpt_path:
            logging.info(f"Found checkpoint for resume: {explicit_ckpt_path}")
            logging.info("Will use EXPLICIT checkpoint loading (disabling NeMo auto-resume to avoid conflicts)")
            use_nemo_auto_resume = False  # Disable NeMo's auto-resume
            if load_optimizer_states and not checkpoint_has_optimizer_state(explicit_ckpt_path):
                load_optimizer_states = False
                strategy.ckpt_load_optimizer = False
                logging.warning(
                    "No optimizer state found in checkpoint; disabling optimizer/scheduler restore."
                )
        else:
            logging.warning(f"No checkpoints found under {ckpt_save_path}")
            logging.info("Will rely on NeMo's auto-discovery for resumption")
            use_nemo_auto_resume = True
    
    # Setup NeMo logger - CRITICAL: resume_if_exists must be False when using explicit ckpt_path
    nemo_logger.setup(trainer, resume_if_exists=use_nemo_auto_resume)

    # Train
    if explicit_ckpt_path:
        logging.info(f"Starting training with EXPLICIT checkpoint: {explicit_ckpt_path}")
        trainer.fit(
            model=model,
            datamodule=data,
            ckpt_path=explicit_ckpt_path
        )
    elif resume_from_checkpoint:
        logging.info("Starting training with NeMo auto-resume...")
        trainer.fit(
            model=model,
            datamodule=data,
        )
    else:
        # For --init-from: weights are loaded via DistributedCheckpointLoader callback
        #   (registered in extra_callbacks, fires on_train_start automatically)
        # For fresh start (no --init-from, no --resume): trains from scratch
        trainer.fit(
            model=model,
            datamodule=data,
        )

    logging.info("Training completed!")


if __name__ == "__main__":
    main()
