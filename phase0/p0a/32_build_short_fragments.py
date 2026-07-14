#!/usr/bin/env python3
"""Regime B prep: in-frame middle short fragments + BC3_aa on fragment AA.

Writes fragment map TSV, nt/AA FASTA, and ``BC3_aa_frag{L}.npy`` aligned to a
fragment metadata table. **Does not** extract MoE F7 on fragments (GPU job).

Confirmatory B eval requires a later ``F7_frag{L}.npy`` (same row order as the
fragment table). Until then, only prep + BC3 artifacts are valid.

**Locked regime strings for retrieval / ``33`` / ``34``:** ``short_fragment_600``
and ``short_fragment_900`` (no ``bp`` suffix). Summary filenames:
``short_fragment_{600,900}_eval_summary.{md,json}``. Schema ``*_bp`` names are
accepted as aliases by ``34_composition_weak_decision.py`` only.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.codon_utils import aa_composition_vector, translate  # noqa: E402
from lib.fasta_io import iter_fasta, write_fasta_record  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("short_fragments")


def middle_inframe_window(seq: str, length: int) -> tuple[str, int, int]:
    """Return (window, start0, end0 exclusive) codon-aligned middle window."""
    if length % 3 != 0:
        raise ValueError(f"fragment length must be multiple of 3, got {length}")
    n = len(seq)
    if n < length:
        raise ValueError("sequence shorter than fragment")
    # Prefer middle start divisible by 3
    start = ((n - length) // 2)
    start -= start % 3
    if start < 0:
        start = 0
    if start + length > n:
        start = n - length
        start -= start % 3
        if start < 0:
            start = 0
    end = start + length
    if end > n or (end - start) != length or start % 3 != 0:
        raise ValueError(f"failed codon-aligned window n={n} L={length}")
    return seq[start:end], start, end


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--nt-fasta", type=Path, default=Path("phase0/cds/cds_sequences.fna"))
    p.add_argument("--lengths", default="600,900",
                   help="Comma-separated fragment lengths (multiples of 3).")
    p.add_argument("--min-extra-nt", type=int, default=90,
                   help="Require nt_length >= frag_len + this (default 90 ≈ 30 aa).")
    p.add_argument("--split-col", default="split_leave_genus")
    p.add_argument("--query-split", default="query")
    p.add_argument("--out-dir", type=Path, default=Path("phase0/fragments"))
    p.add_argument("--fail-yield-ratio", type=float, default=0.5,
                   help="Fail if N_out/N_in < this among long eligible query CDS.")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    lengths = [int(x) for x in args.lengths.split(",") if x.strip()]
    for L in lengths:
        if L % 3 != 0:
            LOG.error("length %d not divisible by 3", L)
            return 1

    if not args.nt_fasta.is_file():
        LOG.error("missing %s", args.nt_fasta)
        return 1

    meta = {}
    with open(args.metadata) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            meta[r["cds_id"]] = r

    nt = {h.split()[0]: s for h, s in iter_fasta(args.nt_fasta)}
    args.out_dir.mkdir(parents=True, exist_ok=True)

    for L in lengths:
        n_in = 0
        records: list[dict[str, str]] = []
        bc3_rows: list[np.ndarray] = []
        fna_path = args.out_dir / f"fragments_{L}bp.fna"
        faa_path = args.out_dir / f"fragments_{L}bp.faa"
        map_path = args.out_dir / f"fragments_{L}bp_map.tsv"
        bc3_path = args.out_dir / f"BC3_aa_frag{L}.npy"

        with open(fna_path, "w") as f_nt, open(faa_path, "w") as f_aa:
            for cid, r in meta.items():
                if r.get("eligible") != "True":
                    continue
                if r.get(args.split_col) != args.query_split:
                    continue
                seq = nt.get(cid)
                if not seq:
                    continue
                if len(seq) < L + args.min_extra_nt:
                    continue
                n_in += 1
                try:
                    window, start, end = middle_inframe_window(seq, L)
                except ValueError:
                    continue
                aa = translate(window, stop_at_stop=False).rstrip("*")
                if len(aa) < 20:
                    continue
                frag_id = f"{cid}|mid{L}|{start}-{end}"
                write_fasta_record(f_nt, frag_id, window)
                write_fasta_record(f_aa, frag_id, aa)
                vec = np.asarray(aa_composition_vector(aa), dtype=np.float32)
                bc3_rows.append(vec)
                records.append({
                    "frag_id": frag_id,
                    "parent_cds_id": cid,
                    "frag_len_nt": str(L),
                    "start0": str(start),
                    "end0": str(end),
                    "strand_corrected": "True",
                    "position": "middle",
                    "aa_length": str(len(aa)),
                })

        if n_in == 0:
            LOG.error("no long eligible CDS for L=%d", L)
            return 1
        yield_ratio = len(records) / n_in
        LOG.info("L=%d N_in=%d N_out=%d yield=%.3f", L, n_in, len(records), yield_ratio)
        if yield_ratio < args.fail_yield_ratio:
            LOG.error(
                "yield %.3f < fail threshold %.3f for L=%d",
                yield_ratio, args.fail_yield_ratio, L,
            )
            return 1

        with open(map_path, "w", newline="") as f:
            w = csv.DictWriter(
                f,
                fieldnames=[
                    "frag_id", "parent_cds_id", "frag_len_nt", "start0", "end0",
                    "strand_corrected", "position", "aa_length",
                ],
                delimiter="\t",
            )
            w.writeheader()
            w.writerows(records)

        bc3 = np.vstack(bc3_rows)
        np.save(bc3_path, bc3)
        map_path.with_suffix(".provenance.json").write_text(json.dumps({
            "generated": utc_now(),
            "code_commit": git_head_sha(_HERE.parents[1]) or "",
            "frag_len": L,
            "n_in": n_in,
            "n_out": len(records),
            "yield": yield_ratio,
            "bc3_shape": list(bc3.shape),
            "moe_note": "F7_frag extract not run by this script",
        }, indent=2) + "\n")
        print(f"wrote {map_path} and {bc3_path} n={len(records)}")

    print(
        "NOTE: MoE F7_frag*{L}.npy must be extracted on GPU from fragment FASTA "
        "before confirmatory Regime B eval."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
