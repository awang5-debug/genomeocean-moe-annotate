#!/usr/bin/env python3
"""Join max atlas AA identity onto Phase 2 prediction TSVs (Workstream B/E).

For each query CDS, compute the maximum MMseqs ``pident`` to any development
atlas member, store as fraction ``max_atlas_identity`` ∈ [0, 1] (matches
``REMOTE_IDENTITY_MAX=0.35`` in ``47_evaluate_phase2_annotator``).

Operational definition = MMseqs pident (same as Regime A remote_family slice).
Does not retune calibration. After joining raw DIAMOND confirm predictions,
re-run bind + stitch + seal with ``FORCE_REBIND=1``.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.fasta_io import iter_fasta, write_fasta_record  # noqa: E402
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("join_remote_identity")


def resolve_mmseqs(user_path: str | None) -> Path:
    if user_path:
        p = Path(user_path)
        if not p.exists():
            raise FileNotFoundError(p)
        return p
    which = shutil.which("mmseqs")
    if which:
        return Path(which)
    fallback = Path("/clusterfs/jgi/groups/gentech/homes/klabutti/bin/mmseqs")
    if fallback.exists():
        return fallback
    raise FileNotFoundError("mmseqs not found; pass --mmseqs")


def fasta_id(header: str) -> str:
    return header.split()[0]


def load_atlas_ids(path: Path) -> set[str]:
    lines = path.read_text().splitlines()
    if not lines:
        return set()
    if "\t" in lines[0]:
        ids: set[str] = set()
        with open(path) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                cid = (r.get("cds_id") or "").strip()
                if cid:
                    ids.add(cid)
        return ids
    ids = set()
    for line in lines:
        cid = line.strip().split()[0] if line.strip() else ""
        if cid and cid.lower() != "cds_id":
            ids.add(cid)
    return ids


def load_query_ids(predictions: Path) -> set[str]:
    ids: set[str] = set()
    with open(predictions) as f:
        for r in csv.DictReader(f, delimiter="\t"):
            qid = (r.get("query_cds_id") or r.get("cds_id") or "").strip()
            if qid:
                ids.add(qid)
    return ids


def write_subset_faa(protein_faa: Path, ids: set[str], out_faa: Path) -> int:
    out_faa.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out_faa, "w") as fout:
        for hdr, seq in iter_fasta(protein_faa):
            cid = fasta_id(hdr)
            if cid in ids:
                write_fasta_record(fout, cid, seq)
                n += 1
    return n


def run_easy_search(
    mmseqs: Path,
    query_faa: Path,
    target_faa: Path,
    out_m8: Path,
    tmp_dir: Path,
    *,
    threads: int,
    max_seqs: int,
) -> Path:
    tmp_dir.mkdir(parents=True, exist_ok=True)
    out_m8.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(mmseqs), "easy-search",
        str(query_faa), str(target_faa), str(out_m8), str(tmp_dir),
        "--threads", str(threads),
        "--max-seqs", str(max_seqs),
        "--format-output", "query,target,pident,alnlen,bits",
    ]
    LOG.info("running: %s", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        LOG.error("stdout: %s", (r.stdout or "")[-2000:])
        LOG.error("stderr: %s", (r.stderr or "")[-2000:])
        raise RuntimeError(f"mmseqs easy-search failed ({r.returncode})")
    return out_m8


def max_pident_by_query(m8: Path) -> dict[str, float]:
    """query → max pident (%)."""
    best: dict[str, float] = {}
    with open(m8) as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            q, _t, pid_s = parts[0], parts[1], parts[2]
            try:
                pid = float(pid_s)
            except ValueError:
                continue
            if q not in best or pid > best[q]:
                best[q] = pid
    return best


def join_predictions(
    predictions: Path,
    max_pct: dict[str, float],
    output: Path,
) -> dict:
    """Join max pident. No MMseqs hit → empty identity (NOT 0.0 / not remote)."""
    with open(predictions) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        raise ValueError(f"empty predictions {predictions}")

    n_joined = 0
    n_missing = 0
    out_rows: list[dict[str, str]] = []
    for r in rows:
        row = dict(r)
        qid = (row.get("query_cds_id") or row.get("cds_id") or "").strip()
        if qid in max_pct:
            # Fraction 0–1 for 47_evaluate REMOTE_IDENTITY_MAX
            row["max_atlas_identity"] = f"{max_pct[qid] / 100.0:.6f}"
            row["max_atlas_pident_pct"] = f"{max_pct[qid]:.3f}"
            row["max_atlas_identity_missing"] = "0"
            n_joined += 1
        else:
            # No hit → exclude from remote_le_35 (empty ≠ 0.0 fake-remote)
            row["max_atlas_identity"] = ""
            row["max_atlas_pident_pct"] = ""
            row["max_atlas_identity_missing"] = "1"
            n_missing += 1
        out_rows.append(row)

    fields = list(out_rows[0].keys())
    for extra in (
        "max_atlas_identity", "max_atlas_pident_pct", "max_atlas_identity_missing",
    ):
        if extra not in fields:
            fields.append(extra)

    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(out_rows)

    n_rows = len(out_rows)
    hit_rate = (n_joined / n_rows) if n_rows else 0.0
    no_hit_rate = (n_missing / n_rows) if n_rows else 0.0
    return {
        "n_rows": n_rows,
        "n_with_mmseqs_hit": n_joined,
        "n_no_hit": n_missing,
        "hit_rate": hit_rate,
        "no_hit_rate": no_hit_rate,
        "output_sha256": file_sha256(output),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--predictions", type=Path, required=True,
                   help="DIAMOND confirm predictions TSV to annotate")
    p.add_argument("--atlas-members", type=Path, required=True)
    p.add_argument("--protein-faa", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True,
                   help="Annotated predictions (may overwrite --predictions)")
    p.add_argument("--work-dir", type=Path,
                   default=Path("phase0/.scratch/remote_identity_confirm"))
    p.add_argument("--pident-m8", type=Path, default=None,
                   help="Reuse prior MMseqs m8 (skip easy-search)")
    p.add_argument("--mmseqs", default=None)
    p.add_argument("--threads", type=int, default=16)
    p.add_argument(
        "--max-seqs", type=int, default=300,
        help="MMseqs --max-seqs (raise overnight to reduce missed better hits)",
    )
    p.add_argument(
        "--min-hit-rate", type=float, default=0.0,
        help="If >0 and observed hit_rate is below this, exit non-zero (incomplete_remote)",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.predictions, args.atlas_members, args.protein_faa):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    atlas_ids = load_atlas_ids(args.atlas_members)
    query_ids = load_query_ids(args.predictions)
    if not atlas_ids or not query_ids:
        LOG.error("empty atlas (%d) or queries (%d)", len(atlas_ids), len(query_ids))
        return 1
    LOG.info("atlas_ids=%d query_ids=%d", len(atlas_ids), len(query_ids))

    args.work_dir.mkdir(parents=True, exist_ok=True)
    m8 = args.pident_m8
    if m8 is None or not m8.is_file():
        mmseqs = resolve_mmseqs(args.mmseqs)
        query_faa = args.work_dir / "queries.faa"
        atlas_faa = args.work_dir / "atlas.faa"
        nq = write_subset_faa(args.protein_faa, query_ids, query_faa)
        na = write_subset_faa(args.protein_faa, atlas_ids, atlas_faa)
        LOG.info("wrote query_faa=%d atlas_faa=%d", nq, na)
        if nq == 0 or na == 0:
            LOG.error("subset FAA empty")
            return 1
        m8 = args.work_dir / "query_vs_atlas.m8"
        run_easy_search(
            mmseqs, query_faa, atlas_faa, m8, args.work_dir / "tmp",
            threads=args.threads, max_seqs=args.max_seqs,
        )
    else:
        LOG.info("reusing pident m8 %s", m8)

    max_pct = max_pident_by_query(m8)
    stats = join_predictions(args.predictions, max_pct, args.output)
    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "atlas_members_sha256": file_sha256(args.atlas_members),
        "predictions_in_sha256": file_sha256(args.predictions),
        "m8_sha256": file_sha256(m8),
        "n_atlas": len(atlas_ids),
        "n_query_ids": len(query_ids),
        "n_queries_with_any_hit": len(max_pct),
        "identity_definition": "mmseqs_pident_max_to_any_development_atlas_member",
        "max_atlas_identity_scale": "fraction_0_1",
        "no_hit_policy": "empty_identity_excluded_from_remote_le_35",
        **stats,
        "claim_boundary": (
            "Supporting remote-identity join for B/E packaging. "
            "No MMseqs hit leaves max_atlas_identity empty (not 0.0). "
            "Does not change broad-gate Pass/Fail."
        ),
    }
    if args.min_hit_rate > 0 and stats["hit_rate"] < args.min_hit_rate:
        side["status"] = "incomplete_remote"
        side["min_hit_rate"] = args.min_hit_rate
    else:
        side["status"] = "ok"
    args.output.with_suffix(args.output.suffix + ".remote_identity.provenance.json").write_text(
        json.dumps(side, indent=2, sort_keys=True) + "\n"
    )
    LOG.info(
        "wrote %s joined=%d no_hit=%d hit_rate=%.4f status=%s",
        args.output,
        stats["n_with_mmseqs_hit"],
        stats["n_no_hit"],
        stats["hit_rate"],
        side["status"],
    )
    if side["status"] == "incomplete_remote":
        LOG.error(
            "hit_rate %.4f < min_hit_rate %.4f — incomplete_remote",
            stats["hit_rate"], args.min_hit_rate,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
