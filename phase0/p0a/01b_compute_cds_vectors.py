#!/usr/bin/env python3
"""Compute `cds_vectors.npz` aligned to `cds_metadata.tsv`.

Reads:
- `cds_metadata.tsv` — for the canonical row order.
- `cds_sequences.fna` — nucleotide (strand-corrected) CDS sequences.
- `protein_sequences.faa` — translated proteins (used for aa_composition).

Writes:
- `cds_vectors.npz` with three float32 arrays:
    - `codon_usage`     (N, 64)   — codon frequency per CDS
    - `aa_composition`  (N, 20)   — amino acid frequency per protein
    - `tetranucleotide` (N, 256)  — 4-mer frequency per CDS
  and a `cds_id` string array (N,) for downstream sanity checks.

Requires numpy (unlike `01_extract_cds.py`, which is stdlib-only). Run on a
compute node with the pipeline conda/venv activated.
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.codon_utils import (  # noqa: E402
    AA_ORDER, CODON_ORDER,
    aa_composition_vector, codon_usage_vector, tetranucleotide_vector,
)
from lib.fasta_io import iter_fasta  # noqa: E402


LOG = logging.getLogger("compute_cds_vectors")


def load_cds_order(tsv_path: Path) -> list[str]:
    with open(tsv_path) as f:
        reader = csv.DictReader(f, delimiter="\t")
        return [row["cds_id"] for row in reader]


def load_fasta_to_dict(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for header, seq in iter_fasta(path):
        seq_id = header.split(None, 1)[0]
        out[seq_id] = seq
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--input_dir", type=Path, required=True,
                   help="Directory containing cds_metadata.tsv, "
                        "cds_sequences.fna, protein_sequences.faa")
    p.add_argument("--output", type=Path,
                   help="Path to cds_vectors.npz (default: <input_dir>/cds_vectors.npz)")
    p.add_argument("--log_level", default="INFO")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    in_dir = args.input_dir
    tsv_path = in_dir / "cds_metadata.tsv"
    nt_path = in_dir / "cds_sequences.fna"
    aa_path = in_dir / "protein_sequences.faa"
    out_path = args.output or (in_dir / "cds_vectors.npz")

    LOG.info("loading canonical CDS ordering from %s", tsv_path)
    cds_ids = load_cds_order(tsv_path)
    n = len(cds_ids)
    LOG.info("%d CDSs to vectorize", n)

    LOG.info("loading nt sequences from %s", nt_path)
    nt = load_fasta_to_dict(nt_path)
    LOG.info("loading aa sequences from %s", aa_path)
    aa = load_fasta_to_dict(aa_path)

    missing_nt = [cid for cid in cds_ids if cid not in nt]
    missing_aa = [cid for cid in cds_ids if cid not in aa]
    if missing_nt:
        LOG.error("%d CDSs missing from %s (first few: %s)",
                  len(missing_nt), nt_path, missing_nt[:3])
        return 1
    if missing_aa:
        LOG.error("%d CDSs missing from %s (first few: %s)",
                  len(missing_aa), aa_path, missing_aa[:3])
        return 1

    codon = np.zeros((n, 64), dtype=np.float32)
    aa_comp = np.zeros((n, 20), dtype=np.float32)
    tetra = np.zeros((n, 256), dtype=np.float32)

    report_every = max(1, n // 20)
    for i, cid in enumerate(cds_ids):
        if i % report_every == 0:
            LOG.info("  vectorizing %d / %d (%.0f%%)", i, n, 100 * i / n)
        codon[i, :] = codon_usage_vector(nt[cid])
        aa_comp[i, :] = aa_composition_vector(aa[cid])
        tetra[i, :] = tetranucleotide_vector(nt[cid])

    LOG.info("writing %s", out_path)
    np.savez_compressed(
        out_path,
        codon_usage=codon,
        aa_composition=aa_comp,
        tetranucleotide=tetra,
        cds_id=np.array(cds_ids, dtype=object),
        codon_order=np.array(CODON_ORDER, dtype=object),
        aa_order=np.array(AA_ORDER, dtype=object),
    )
    LOG.info("done: codon_usage=%s aa_composition=%s tetranucleotide=%s",
             codon.shape, aa_comp.shape, tetra.shape)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
