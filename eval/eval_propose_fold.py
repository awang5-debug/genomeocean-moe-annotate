#!/usr/bin/env python3
"""
Propose-and-fold evaluation: generate DNA → extract ORFs → translate → fold → score.

Evaluates generative quality of genomic foundation models by testing whether
generated DNA encodes plausible proteins (measured by ESMFold pLDDT).

Pipeline:
  1. Generate DNA sequences (autoregressive, from [CLS] seed)
  2. Extract ORFs with pyrodigal (metagenome mode)
  3. Translate to protein sequences, filter by length
  4. Fold with ESMFold, score pLDDT
  5. Compare to baselines (random DNA, natural genome ORFs)

Supports both dense HuggingFace models and MoE NeMo/Megatron checkpoints.
"""

import argparse
import json
import logging
import os
import random
import time

import numpy as np
import pyrodigal
import torch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

# ---------------------------------------------------------------------------
# DNA Generation
# ---------------------------------------------------------------------------


def generate_dense(model, tokenizer, num_seqs, max_tokens, temperature, top_k, device,
                    batch_size=64):
    """Generate DNA sequences from a HuggingFace dense model (batched, KV-cached)."""
    sequences = []
    cls_id = tokenizer.cls_token_id or 1
    pad_id = tokenizer.pad_token_id or 3
    eos_id = tokenizer.sep_token_id or 2

    for start in range(0, num_seqs, batch_size):
        bs = min(batch_size, num_seqs - start)
        input_ids = torch.full((bs, 1), cls_id, dtype=torch.long, device=device)
        with torch.no_grad():
            out = model.generate(
                input_ids,
                max_new_tokens=max_tokens,
                do_sample=True,
                temperature=temperature,
                top_k=top_k,
                pad_token_id=pad_id,
                eos_token_id=eos_id,
            )
        for j in range(bs):
            seq = tokenizer.decode(out[j], skip_special_tokens=True).replace(" ", "")
            sequences.append(seq)
        logging.info("  Generated %d/%d sequences", len(sequences), num_seqs)

    return sequences


def generate_moe(model, tokenizer, num_seqs, max_tokens, temperature, top_k, device):
    """Generate DNA sequences from a Megatron MoE model with KV caching."""
    mc = model.module if hasattr(model, "module") else model
    vocab_size = mc.config.vocab_size if hasattr(mc.config, "vocab_size") else 4096

    cls_id = tokenizer.cls_token_id or 1
    sep_id = tokenizer.sep_token_id or 2

    # Hook to capture logits from the output layer
    captured = {}

    def hook_fn(module, inp, outp):
        tensor = outp[0] if isinstance(outp, tuple) else outp
        captured["logits"] = tensor.detach()

    handle = mc.output_layer.register_forward_hook(hook_fn)

    # Check if model supports inference_params for KV caching
    try:
        from megatron.core.inference.common_inference_params import CommonInferenceParams
        from megatron.core.models.gpt.gpt_layer_specs import _get_mlp_module_spec
        has_kv_cache = True
    except ImportError:
        has_kv_cache = False

    sequences = []
    try:
        for i in range(num_seqs):
            token_ids = [cls_id]

            # Try KV-cached generation via Megatron InferenceParams
            if has_kv_cache:
                try:
                    from megatron.core.inference_params import InferenceParams
                except ImportError:
                    try:
                        from megatron.core.transformer.transformer_config import InferenceParams
                    except ImportError:
                        has_kv_cache = False

            if has_kv_cache:
                try:
                    max_seq = max_tokens + 1
                    inference_params = InferenceParams(
                        max_batch_size=1,
                        max_sequence_length=max_seq,
                    )

                    # Prefill: run CLS token
                    input_ids = torch.tensor([[cls_id]], device=device)
                    position_ids = torch.tensor([[0]], device=device)
                    with torch.no_grad():
                        mc.forward(
                            input_ids=input_ids,
                            position_ids=position_ids,
                            attention_mask=None,
                            inference_params=inference_params,
                        )
                    inference_params.sequence_len_offset += 1

                    logits = captured["logits"][-1, 0, :vocab_size]
                    logits = logits / temperature
                    if top_k > 0:
                        topk_vals, topk_idx = torch.topk(logits, top_k)
                        mask = torch.full_like(logits, float("-inf"))
                        mask.scatter_(0, topk_idx, topk_vals)
                        logits = mask
                    probs = torch.softmax(logits, dim=0)
                    next_token = torch.multinomial(probs, 1).item()

                    # Decode loop with KV cache
                    for step in range(1, max_tokens):
                        if next_token == sep_id:
                            break
                        token_ids.append(next_token)

                        input_ids = torch.tensor([[next_token]], device=device)
                        position_ids = torch.tensor([[step]], device=device)
                        with torch.no_grad():
                            mc.forward(
                                input_ids=input_ids,
                                position_ids=position_ids,
                                attention_mask=None,
                                inference_params=inference_params,
                            )
                        inference_params.sequence_len_offset += 1

                        logits = captured["logits"][-1, 0, :vocab_size]
                        logits = logits / temperature
                        if top_k > 0:
                            topk_vals, topk_idx = torch.topk(logits, top_k)
                            mask = torch.full_like(logits, float("-inf"))
                            mask.scatter_(0, topk_idx, topk_vals)
                            logits = mask
                        probs = torch.softmax(logits, dim=0)
                        next_token = torch.multinomial(probs, 1).item()

                    seq = tokenizer.decode(token_ids, skip_special_tokens=True).replace(" ", "")
                    sequences.append(seq)
                    if (i + 1) % 100 == 0:
                        logging.info("  Generated %d/%d sequences", i + 1, num_seqs)
                    continue
                except Exception as e:
                    if i == 0:
                        logging.warning("KV cache failed, falling back to full-context: %s", e)
                    has_kv_cache = False

            # Fallback: full-context forward (no KV cache)
            for _ in range(max_tokens):
                input_ids = torch.tensor([token_ids], device=device)
                position_ids = torch.arange(len(token_ids), device=device).unsqueeze(0)

                with torch.no_grad():
                    mc.forward(input_ids=input_ids, position_ids=position_ids, attention_mask=None)

                logits = captured["logits"][-1, 0, :vocab_size]
                logits = logits / temperature
                if top_k > 0:
                    topk_vals, topk_idx = torch.topk(logits, top_k)
                    mask = torch.full_like(logits, float("-inf"))
                    mask.scatter_(0, topk_idx, topk_vals)
                    logits = mask

                probs = torch.softmax(logits, dim=0)
                next_token = torch.multinomial(probs, 1).item()

                if next_token == sep_id:
                    break
                token_ids.append(next_token)

            seq = tokenizer.decode(token_ids, skip_special_tokens=True).replace(" ", "")
            sequences.append(seq)
            if (i + 1) % 100 == 0:
                logging.info("  Generated %d/%d sequences", i + 1, num_seqs)
    finally:
        handle.remove()

    return sequences


def generate_random_dna(num_seqs, length_bp):
    """Generate random DNA sequences as baseline."""
    sequences = []
    for _ in range(num_seqs):
        seq = "".join(random.choices("ACGT", k=length_bp))
        sequences.append(seq)
    return sequences


# ---------------------------------------------------------------------------
# ORF Extraction
# ---------------------------------------------------------------------------


def extract_orfs(sequences, min_aa=30, max_aa=1024):
    """Extract ORFs from DNA sequences using pyrodigal (metagenome mode).

    Returns list of dicts with keys: seq_idx, dna, protein, length_aa, start, end, strand.
    """
    orf_finder = pyrodigal.GeneFinder(meta=True)
    orfs = []

    for seq_idx, seq in enumerate(sequences):
        if len(seq) < 100:
            continue
        try:
            genes = orf_finder.find_genes(seq.encode())
        except Exception:
            continue

        for j in range(len(genes)):
            gene = genes[j]
            protein = gene.translate()
            if protein and protein.endswith("*"):
                protein = protein[:-1]  # remove stop codon
            length_aa = len(protein) if protein else 0
            if min_aa <= length_aa <= max_aa:
                orfs.append({
                    "seq_idx": seq_idx,
                    "protein": protein,
                    "length_aa": length_aa,
                    "start": gene.begin,
                    "end": gene.end,
                    "strand": gene.strand,
                })

    return orfs


# ---------------------------------------------------------------------------
# ESMFold scoring
# ---------------------------------------------------------------------------


def load_esmfold(device="cuda"):
    """Load ESMFold model once (reuse across multiple fold_and_score calls)."""
    from transformers import EsmForProteinFolding, AutoTokenizer

    logging.info("Loading ESMFold model (HuggingFace)...")
    tokenizer = AutoTokenizer.from_pretrained("facebook/esmfold_v1")
    esmfold = EsmForProteinFolding.from_pretrained("facebook/esmfold_v1", low_cpu_mem_usage=True)
    esmfold = esmfold.eval().to(device)
    esmfold.trunk.set_chunk_size(128)
    return esmfold, tokenizer


def fold_and_score(orfs, esmfold, tokenizer, device="cuda"):
    """Fold proteins with ESMFold and return per-protein mean pLDDT (0-100 scale)."""
    results = []
    for i, orf in enumerate(orfs):
        protein_seq = orf["protein"]
        try:
            inputs = tokenizer([protein_seq], return_tensors="pt", padding=False, add_special_tokens=False)
            inputs = {k: v.to(device) for k, v in inputs.items()}

            with torch.no_grad():
                output = esmfold(**inputs)

            # pLDDT is in output.plddt, shape (batch, seq_len), scale 0-1
            plddt = output.plddt[0].cpu().numpy() * 100  # convert to 0-100 scale
            mean_plddt = float(np.mean(plddt))

            results.append({
                **orf,
                "mean_plddt": round(mean_plddt, 2),
            })

        except Exception as e:
            logging.warning("ESMFold failed for ORF %d (len=%d): %s", i, orf["length_aa"], str(e)[:100])
            results.append({**orf, "mean_plddt": 0.0})

        if (i + 1) % 50 == 0:
            logging.info("  Folded %d/%d proteins", i + 1, len(orfs))

    return results


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def compute_metrics(sequences, orfs, fold_results):
    """Compute propose-and-fold metrics."""
    total_seqs = len(sequences)
    total_bp = sum(len(s) for s in sequences)
    total_orfs = len(orfs)
    coding_bp = sum(o["length_aa"] * 3 for o in orfs)

    plddt_values = [r["mean_plddt"] for r in fold_results if r["mean_plddt"] > 0]
    orf_lengths = [o["length_aa"] for o in orfs]

    metrics = {
        "num_sequences": total_seqs,
        "total_bp": total_bp,
        "mean_seq_length_bp": round(total_bp / total_seqs, 1) if total_seqs > 0 else 0,
        "total_orfs": total_orfs,
        "orfs_per_sequence": round(total_orfs / total_seqs, 2) if total_seqs > 0 else 0,
        "coding_density": round(coding_bp / total_bp, 4) if total_bp > 0 else 0,
        "mean_orf_length_aa": round(np.mean(orf_lengths), 1) if orf_lengths else 0,
        "median_orf_length_aa": round(float(np.median(orf_lengths)), 1) if orf_lengths else 0,
        "num_folded": len(plddt_values),
        "mean_plddt": round(np.mean(plddt_values), 2) if plddt_values else 0,
        "median_plddt": round(float(np.median(plddt_values)), 2) if plddt_values else 0,
        "frac_plddt_gt_50": round(sum(1 for p in plddt_values if p > 50) / len(plddt_values), 4) if plddt_values else 0,
        "frac_plddt_gt_70": round(sum(1 for p in plddt_values if p > 70) / len(plddt_values), 4) if plddt_values else 0,
        "plddt_distribution": {
            "p10": round(float(np.percentile(plddt_values, 10)), 2) if plddt_values else 0,
            "p25": round(float(np.percentile(plddt_values, 25)), 2) if plddt_values else 0,
            "p50": round(float(np.percentile(plddt_values, 50)), 2) if plddt_values else 0,
            "p75": round(float(np.percentile(plddt_values, 75)), 2) if plddt_values else 0,
            "p90": round(float(np.percentile(plddt_values, 90)), 2) if plddt_values else 0,
        },
    }
    return metrics


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(description="Propose-and-fold evaluation")
    # Model specification
    parser.add_argument("--model", type=str, help="HuggingFace model path (dense)")
    parser.add_argument("--checkpoint", type=str, help="MoE checkpoint path")
    parser.add_argument("--config", type=str, help="MoE YAML config path")
    parser.add_argument("--tokenizer", type=str, default="DOEJGI/GenomeOcean-4B")
    # Generation parameters
    parser.add_argument("--num-seqs", type=int, default=1000)
    parser.add_argument("--max-tokens", type=int, default=256, help="Max tokens per generated sequence (~1024 bp)")
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--seed", type=int, default=42)
    # ORF filtering
    parser.add_argument("--min-aa", type=int, default=30)
    parser.add_argument("--max-aa", type=int, default=1024)
    # Processing
    parser.add_argument("--seq-length", type=int, default=1024)
    parser.add_argument("--device", type=str, default="cuda")
    # Baselines
    parser.add_argument("--include-random", action="store_true", help="Also evaluate random DNA baseline")
    parser.add_argument("--natural-fasta", type=str, help="FASTA of natural genome for ORF baseline")
    # Output
    parser.add_argument("--output-dir", type=str, required=True)
    parser.add_argument("--model-name", type=str, default="model")
    # Stages (allow running subset)
    parser.add_argument("--skip-fold", action="store_true", help="Skip ESMFold (only generate + extract ORFs)")
    parser.add_argument("--fold-only", type=str, default=None,
                        help="Skip generation; load sequences from this file and fold them")

    args = parser.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    os.makedirs(args.output_dir, exist_ok=True)
    device = args.device

    # --- Stage 1: Generate sequences ---
    if args.fold_only:
        logging.info("Loading pre-generated sequences from %s", args.fold_only)
        with open(args.fold_only) as f:
            sequences = [line.strip() for line in f if line.strip()]
        gen_time = 0.0
        logging.info("Loaded %d sequences (mean length: %.0f bp)",
                     len(sequences), np.mean([len(s) for s in sequences]))
    else:
        if args.model:
            logging.info("Loading dense model from %s", args.model)
            from eval_utils import load_dense_model
            model, tokenizer = load_dense_model(args)
            generate_fn = generate_dense
        elif args.checkpoint:
            if not args.config:
                parser.error("--config is required for MoE models")
            logging.info("Loading MoE model from %s", args.checkpoint)
            from eval_utils import init_distributed, init_parallel_state, load_moe_model
            init_distributed()
            init_parallel_state()
            model, tokenizer = load_moe_model(args)
            generate_fn = generate_moe
        else:
            parser.error("Either --model or --checkpoint + --config required")

        device = next(model.parameters()).device

        logging.info("Generating %d sequences (max_tokens=%d, temp=%.1f, top_k=%d)...",
                     args.num_seqs, args.max_tokens, args.temperature, args.top_k)
        t0 = time.time()
        sequences = generate_fn(model, tokenizer, args.num_seqs, args.max_tokens,
                                args.temperature, args.top_k, device)
        gen_time = time.time() - t0
        logging.info("Generated %d sequences in %.1fs (mean length: %.0f bp)",
                     len(sequences), gen_time, np.mean([len(s) for s in sequences]))

        # Save generated sequences
        seq_path = os.path.join(args.output_dir, f"{args.model_name}_sequences.txt")
        with open(seq_path, "w") as f:
            for seq in sequences:
                f.write(seq + "\n")

        # Free model memory before ESMFold
        del model
        torch.cuda.empty_cache()

    # --- Stage 2: Extract ORFs ---
    logging.info("Extracting ORFs (min_aa=%d, max_aa=%d)...", args.min_aa, args.max_aa)
    orfs = extract_orfs(sequences, min_aa=args.min_aa, max_aa=args.max_aa)
    logging.info("Extracted %d ORFs from %d sequences (%.2f ORFs/seq)",
                 len(orfs), len(sequences), len(orfs) / len(sequences) if sequences else 0)

    if not orfs:
        logging.warning("No ORFs found! Saving empty results.")
        results = {"model_name": args.model_name, "metrics": compute_metrics(sequences, [], []),
                    "generation_time_s": round(gen_time, 1)}
        with open(os.path.join(args.output_dir, f"{args.model_name}.json"), "w") as f:
            json.dump(results, f, indent=2)
        return

    # --- Stage 3: Fold and score ---
    esmfold_model, esmfold_tok = None, None
    if args.skip_fold:
        logging.info("Skipping ESMFold (--skip-fold)")
        fold_results = [{**o, "mean_plddt": 0.0} for o in orfs]
    else:
        esmfold_model, esmfold_tok = load_esmfold(device=device)
        logging.info("Folding %d proteins with ESMFold...", len(orfs))
        t0 = time.time()
        fold_results = fold_and_score(orfs, esmfold_model, esmfold_tok, device=device)
        fold_time = time.time() - t0
        logging.info("Folded %d proteins in %.1fs", len(fold_results), fold_time)

    # --- Stage 4: Compute metrics ---
    metrics = compute_metrics(sequences, orfs, fold_results)
    metrics["generation_time_s"] = round(gen_time, 1)

    logging.info("=" * 60)
    logging.info("RESULTS for %s:", args.model_name)
    logging.info("  Sequences: %d, Total bp: %d", metrics["num_sequences"], metrics["total_bp"])
    logging.info("  ORFs: %d (%.2f/seq), Coding density: %.1f%%",
                 metrics["total_orfs"], metrics["orfs_per_sequence"], metrics["coding_density"] * 100)
    logging.info("  Mean ORF length: %.0f aa, Median: %.0f aa",
                 metrics["mean_orf_length_aa"], metrics["median_orf_length_aa"])
    if not args.skip_fold:
        logging.info("  Mean pLDDT: %.1f, Median: %.1f", metrics["mean_plddt"], metrics["median_plddt"])
        logging.info("  Fraction pLDDT>50: %.1f%%, pLDDT>70: %.1f%%",
                     metrics["frac_plddt_gt_50"] * 100, metrics["frac_plddt_gt_70"] * 100)

    # --- Baselines ---
    all_results = {args.model_name: metrics}

    if args.include_random:
        logging.info("Running random DNA baseline...")
        mean_len = int(np.mean([len(s) for s in sequences]))
        random_seqs = generate_random_dna(args.num_seqs, mean_len)
        random_orfs = extract_orfs(random_seqs, min_aa=args.min_aa, max_aa=args.max_aa)
        logging.info("Random baseline: %d ORFs from %d sequences", len(random_orfs), len(random_seqs))

        if random_orfs and not args.skip_fold:
            random_fold = fold_and_score(random_orfs, esmfold_model, esmfold_tok, device=device)
        else:
            random_fold = [{**o, "mean_plddt": 0.0} for o in random_orfs]

        random_metrics = compute_metrics(random_seqs, random_orfs, random_fold)
        all_results["random_dna"] = random_metrics
        logging.info("Random: ORFs/seq=%.2f, coding_density=%.1f%%, mean_pLDDT=%.1f",
                     random_metrics["orfs_per_sequence"], random_metrics["coding_density"] * 100,
                     random_metrics["mean_plddt"])

    if args.natural_fasta:
        logging.info("Running natural genome baseline from %s...", args.natural_fasta)
        natural_seqs = []
        with open(args.natural_fasta) as f:
            current_seq = []
            for line in f:
                line = line.strip()
                if line.startswith(">"):
                    if current_seq:
                        full = "".join(current_seq)
                        # Chunk into similar length as generated sequences
                        mean_len = int(np.mean([len(s) for s in sequences]))
                        for j in range(0, len(full), mean_len):
                            chunk = full[j:j + mean_len]
                            if len(chunk) >= 100:
                                natural_seqs.append(chunk)
                    current_seq = []
                else:
                    current_seq.append(line)
            if current_seq:
                full = "".join(current_seq)
                mean_len = int(np.mean([len(s) for s in sequences]))
                for j in range(0, len(full), mean_len):
                    chunk = full[j:j + mean_len]
                    if len(chunk) >= 100:
                        natural_seqs.append(chunk)

        # Sample same number as generated
        if len(natural_seqs) > args.num_seqs:
            natural_seqs = random.sample(natural_seqs, args.num_seqs)

        natural_orfs = extract_orfs(natural_seqs, min_aa=args.min_aa, max_aa=args.max_aa)
        logging.info("Natural baseline: %d ORFs from %d sequences", len(natural_orfs), len(natural_seqs))

        if natural_orfs and not args.skip_fold:
            natural_fold = fold_and_score(natural_orfs, esmfold_model, esmfold_tok, device=device)
        else:
            natural_fold = [{**o, "mean_plddt": 0.0} for o in natural_orfs]

        natural_metrics = compute_metrics(natural_seqs, natural_orfs, natural_fold)
        all_results["natural_genome"] = natural_metrics

    # Save results
    output = {"model_name": args.model_name, "results": all_results}
    out_path = os.path.join(args.output_dir, f"{args.model_name}.json")
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)
    logging.info("Results saved to %s", out_path)


if __name__ == "__main__":
    main()
