#!/usr/bin/env python3
"""Cluster CDS proteins at 90 / 70 / 50 % amino-acid identity with MMseqs2.

Wraps `mmseqs easy-cluster` at three identity thresholds and emits three
schema-compliant TSVs plus provenance sidecars:

- `identity_clusters_90.tsv`  (+ .provenance.json)
- `identity_clusters_70.tsv`
- `identity_clusters_50.tsv`

Each TSV matches `schemas/identity_clusters.md`: one row per **eligible** CDS
in `cds_metadata.tsv` (defined by the `eligible == True` flag), with columns
`cds_id`, `cluster_id`, `is_representative`, `cluster_size`, `seq_identity_pct`.

Stdlib-only; shells out to `mmseqs`. Deterministic given a fixed MMseqs2
version and identical inputs; MMseqs2's `--min-seq-id` clustering is greedy
and depends on input ordering, so the extractor's canonical row order is
what makes this reproducible.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.fasta_io import iter_fasta, write_fasta_record  # noqa: E402
from lib.provenance import utc_now, git_head_sha, file_sha256  # noqa: E402


LOG = logging.getLogger("identity_clusters")


# ---------------------------------------------------------------------------
# MMseqs2 wrapper
# ---------------------------------------------------------------------------

def resolve_mmseqs(user_path: str | None) -> Path:
    """Locate the mmseqs binary. Honour --mmseqs, else PATH, else the
    known klabutti install on Dori (documented in tools_audit.md)."""
    if user_path:
        p = Path(user_path)
        if p.exists():
            return p
        raise FileNotFoundError(f"--mmseqs {user_path} does not exist")
    which = shutil.which("mmseqs")
    if which:
        return Path(which)
    fallback = Path("/clusterfs/jgi/groups/gentech/homes/klabutti/bin/mmseqs")
    if fallback.exists():
        return fallback
    raise FileNotFoundError(
        "mmseqs not found in PATH; install or pass --mmseqs /path/to/mmseqs"
    )


def mmseqs_version(mmseqs: Path) -> str:
    r = subprocess.run([str(mmseqs), "version"], capture_output=True, text=True)
    return (r.stdout or r.stderr).strip().splitlines()[0]


def run_easy_cluster(
    mmseqs: Path, in_faa: Path, out_prefix: Path, tmp_dir: Path,
    *, min_seq_id: float, coverage: float, cov_mode: int, threads: int,
) -> Path:
    """Run `mmseqs easy-cluster` and return the path to the resulting
    `<prefix>_cluster.tsv`."""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(mmseqs), "easy-cluster",
        str(in_faa), str(out_prefix), str(tmp_dir),
        "--min-seq-id", f"{min_seq_id:.3f}",
        "-c", f"{coverage:.3f}",
        "--cov-mode", str(cov_mode),
        "--threads", str(threads),
    ]
    LOG.info("running: %s", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        LOG.error("mmseqs stdout: %s", r.stdout[-1500:])
        LOG.error("mmseqs stderr: %s", r.stderr[-1500:])
        raise RuntimeError(f"mmseqs easy-cluster failed (exit {r.returncode})")
    cluster_tsv = out_prefix.parent / f"{out_prefix.name}_cluster.tsv"
    if not cluster_tsv.exists():
        raise FileNotFoundError(f"expected mmseqs output {cluster_tsv} missing")
    return cluster_tsv


# ---------------------------------------------------------------------------
# Metadata / eligibility helpers
# ---------------------------------------------------------------------------

def load_eligible_cds_ids(metadata_tsv: Path) -> tuple[list[str], set[str]]:
    """Return `(row_order, eligible_set)`.

    `row_order` preserves `cds_metadata.tsv` row order (canonical). Only rows
    with `eligible == True` are considered; the returned `row_order` list is
    already filtered to eligible-only.
    """
    row_order: list[str] = []
    eligible: set[str] = set()
    with open(metadata_tsv) as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            if row.get("eligible", "").strip() == "True":
                row_order.append(row["cds_id"])
                eligible.add(row["cds_id"])
    return row_order, eligible


def write_eligible_fasta(
    src_faa: Path, dst_faa: Path, eligible_ids: set[str],
) -> tuple[int, int]:
    """Filter `src_faa` down to the eligible IDs into `dst_faa`. Returns
    `(n_written, n_skipped)`.

    The output FASTA preserves the input file's record order so that MMseqs2
    clustering (which is order-sensitive at ties) is reproducible.
    """
    n_written = 0
    n_skipped = 0
    dst_faa.parent.mkdir(parents=True, exist_ok=True)
    with open(dst_faa, "w") as out:
        for header, seq in iter_fasta(src_faa):
            cid = header.split(None, 1)[0]
            if cid in eligible_ids:
                write_fasta_record(out, cid, seq)
                n_written += 1
            else:
                n_skipped += 1
    return n_written, n_skipped


# ---------------------------------------------------------------------------
# Emit the schema-compliant per-identity TSV
# ---------------------------------------------------------------------------

def parse_mmseqs_cluster_tsv(path: Path) -> dict[str, str]:
    """`clusterRes_cluster.tsv` is `representative<TAB>member` per line. Return
    a `{member: representative}` map."""
    member_to_rep: dict[str, str] = {}
    with open(path) as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            rep, mem = parts[0], parts[1]
            member_to_rep[mem] = rep
    return member_to_rep


def emit_identity_clusters_tsv(
    out_tsv: Path,
    row_order: list[str],
    member_to_rep: dict[str, str],
    identity_pct: float,
) -> tuple[int, int, int]:
    """Write the schema TSV and return `(n_rows, n_clusters, n_missing)`.

    `n_missing` counts eligible CDSs that MMseqs2 did not assign to any
    cluster (should be zero in normal runs; non-zero indicates a coverage or
    length pre-filter mismatch).
    """
    cluster_sizes: Counter = Counter(member_to_rep.values())
    n_missing = 0
    with open(out_tsv, "w") as f:
        f.write("cds_id\tcluster_id\tis_representative\tcluster_size\tseq_identity_pct\n")
        for cid in row_order:
            rep = member_to_rep.get(cid)
            if rep is None:
                n_missing += 1
                continue
            size = cluster_sizes[rep]
            is_rep = (cid == rep)
            f.write(f"{cid}\t{rep}\t{'True' if is_rep else 'False'}"
                    f"\t{size}\t{identity_pct:.1f}\n")
    return len(row_order) - n_missing, len(cluster_sizes), n_missing


def write_provenance(
    out_json: Path,
    *,
    input_faa: Path,
    metadata_tsv: Path,
    mmseqs: Path,
    mmseqs_ver: str,
    identity_pct: float,
    coverage: float,
    cov_mode: int,
    threads: int,
    seed: int,
    n_rows: int,
    n_clusters: int,
    n_missing: int,
    command: list[str],
) -> None:
    doc = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(Path(__file__).resolve().parents[2]),
        "extraction_script": "phase0/p0a/04_identity_clusters.py",
        "seed": seed,
        "identity_pct": identity_pct,
        "coverage": coverage,
        "cov_mode": cov_mode,
        "threads": threads,
        "mmseqs_binary": str(mmseqs),
        "mmseqs_version": mmseqs_ver,
        "command": command,
        "input_protein_faa": str(input_faa),
        "input_protein_faa_sha256": file_sha256(input_faa) if input_faa.exists() else None,
        "input_metadata_tsv": str(metadata_tsv),
        "input_metadata_tsv_sha256": file_sha256(metadata_tsv) if metadata_tsv.exists() else None,
        "n_rows": n_rows,
        "n_clusters": n_clusters,
        "n_missing_from_clusters": n_missing,
    }
    with open(out_json, "w") as f:
        json.dump(doc, f, indent=2, sort_keys=False)
        f.write("\n")


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

DEFAULT_THRESHOLDS: tuple[tuple[float, float], ...] = (
    (0.90, 90.0),
    (0.70, 70.0),
    (0.50, 50.0),
)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, required=True,
                   help="cds_metadata.tsv (eligible == True rows only are clustered).")
    p.add_argument("--protein_faa", type=Path, required=True,
                   help="protein_sequences.faa emitted by 01_extract_cds.py.")
    p.add_argument("--output_dir", type=Path, required=True,
                   help="Where to write identity_clusters_{90,70,50}.tsv "
                        "and provenance sidecars.")
    p.add_argument("--tmp_dir", type=Path,
                   help="MMseqs2 tmp dir (default: <output_dir>/tmp).")
    p.add_argument("--mmseqs", type=str, default=None,
                   help="Path to mmseqs binary (default: PATH lookup with a "
                        "Dori fallback documented in phase0/data/tools_audit.md).")
    p.add_argument("--coverage", type=float, default=0.8,
                   help="MMseqs2 -c coverage threshold (default 0.8).")
    p.add_argument("--cov_mode", type=int, default=0,
                   help="MMseqs2 --cov-mode (default 0 = bidirectional).")
    p.add_argument("--thresholds", type=str, default="0.90:90,0.70:70,0.50:50",
                   help="Comma-separated `min_seq_id:identity_pct` pairs. "
                        "Default matches the plan's 90/70/50 percent settings.")
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--seed", type=int, default=0,
                   help="Recorded in provenance (MMseqs2 easy-cluster is "
                        "deterministic given input order, but we record it).")
    p.add_argument("--log_level", default="INFO")
    args = p.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    thresholds: list[tuple[float, float]] = []
    for part in args.thresholds.split(","):
        part = part.strip()
        if not part:
            continue
        min_id_s, pct_s = part.split(":")
        thresholds.append((float(min_id_s), float(pct_s)))
    if not thresholds:
        raise SystemExit("no --thresholds parsed")

    mmseqs = resolve_mmseqs(args.mmseqs)
    ver = mmseqs_version(mmseqs)
    LOG.info("mmseqs at %s (version %s)", mmseqs, ver)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    tmp_root = args.tmp_dir or (args.output_dir / "tmp")
    tmp_root.mkdir(parents=True, exist_ok=True)

    row_order, eligible = load_eligible_cds_ids(args.metadata)
    LOG.info("%d eligible CDSs (of %d rows) from %s",
             len(eligible), sum(1 for _ in open(args.metadata)) - 1, args.metadata)

    filtered_faa = args.output_dir / "eligible_proteins.faa"
    n_written, n_skipped = write_eligible_fasta(args.protein_faa, filtered_faa, eligible)
    LOG.info("filtered protein FASTA: %d eligible, %d skipped → %s",
             n_written, n_skipped, filtered_faa)
    if n_written != len(eligible):
        LOG.warning("expected %d eligible sequences but wrote %d "
                    "(FASTA may have missing IDs)",
                    len(eligible), n_written)

    for min_seq_id, pct in thresholds:
        pct_int = int(round(pct))
        prefix = args.output_dir / f"clusterRes_{pct_int}"
        per_tmp = tmp_root / f"tmp_{pct_int}"
        LOG.info("=== clustering at min-seq-id=%.2f (%s%%) ===", min_seq_id, pct_int)
        cluster_tsv = run_easy_cluster(
            mmseqs, filtered_faa, prefix, per_tmp,
            min_seq_id=min_seq_id, coverage=args.coverage,
            cov_mode=args.cov_mode, threads=args.threads,
        )
        member_to_rep = parse_mmseqs_cluster_tsv(cluster_tsv)
        LOG.info("mmseqs assigned %d members to %d clusters",
                 len(member_to_rep), len(set(member_to_rep.values())))

        out_tsv = args.output_dir / f"identity_clusters_{pct_int}.tsv"
        out_json = args.output_dir / f"identity_clusters_{pct_int}.provenance.json"
        n_rows, n_clusters, n_missing = emit_identity_clusters_tsv(
            out_tsv, row_order, member_to_rep, pct,
        )
        cmd_list = [
            str(mmseqs), "easy-cluster", str(filtered_faa), str(prefix), str(per_tmp),
            "--min-seq-id", f"{min_seq_id:.3f}", "-c", f"{args.coverage:.3f}",
            "--cov-mode", str(args.cov_mode), "--threads", str(args.threads),
        ]
        write_provenance(
            out_json,
            input_faa=filtered_faa, metadata_tsv=args.metadata,
            mmseqs=mmseqs, mmseqs_ver=ver,
            identity_pct=pct, coverage=args.coverage,
            cov_mode=args.cov_mode, threads=args.threads, seed=args.seed,
            n_rows=n_rows, n_clusters=n_clusters, n_missing=n_missing,
            command=cmd_list,
        )
        LOG.info("wrote %s (%d rows, %d clusters, %d missing)",
                 out_tsv, n_rows, n_clusters, n_missing)

    LOG.info("done. cleanup: remove %s manually if disk is tight.", tmp_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
