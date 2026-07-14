#!/usr/bin/env python3
"""Build Regime A remote_family query slice (max same-family AA %id ≤ threshold).

After leave_genus atlas membership and hard (cluster_70) identity exclusion,
each family-labeled query keeps the **maximum** MMseqs easy-search %id to any
remaining same-family atlas CDS. Queries with max_id ≤ ``--max-pident`` and
≥ ``--min-same-family-atlas`` neighbors enter the slice.

Operational definition of identity = MMseqs ``pident`` (not Needleman–Wunsch).

**MMseqs reuse:** By default this script always re-runs easy-search into
``--work-dir`` (safe when bumping ``--max-seqs``). To reuse a prior m8, pass
``--pident-m8 PATH`` explicitly — there is no silent cache hit without that flag.
"""

from __future__ import annotations

import argparse
import csv
import logging
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

from lib.fasta_io import iter_fasta, write_fasta_record  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402
import importlib.util

_spec = importlib.util.spec_from_file_location("ret08", _HERE / "08_retrieval.py")
assert _spec and _spec.loader
_ret = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ret)

LOG = logging.getLogger("remote_family_slice")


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


def load_pident_pairs(m8: Path) -> dict[tuple[str, str], float]:
    """Map (query, target) → max pident seen."""
    best: dict[tuple[str, str], float] = {}
    with open(m8) as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 3:
                continue
            q, t, pid_s = parts[0], parts[1], parts[2]
            try:
                pid = float(pid_s)
            except ValueError:
                continue
            key = (q, t)
            if key not in best or pid > best[key]:
                best[key] = pid
    return best


def select_remote_queries(
    *,
    rows: list[dict[str, str]],
    family_map: dict[str, dict[str, str]],
    atlas_idx: list[int],
    query_idx: list[int],
    pident: dict[tuple[str, str], float],
    max_pident: float,
    min_same_family: int,
    identity: str,
    require_observed: bool = False,
) -> tuple[list[dict[str, str]], dict[str, int]]:
    atlas_rows = [rows[i] for i in atlas_idx]
    atlas_cds = [rows[i]["cds_id"] for i in atlas_idx]
    atlas_by_family: dict[str, list[int]] = defaultdict(list)
    for j, i in enumerate(atlas_idx):
        fam = _ret.label_for_row(rows[i], "family", family_map)
        if fam:
            atlas_by_family[fam].append(j)

    out_rows: list[dict[str, str]] = []
    qc = Counter()
    for qi in query_idx:
        q_row = rows[qi]
        qid = q_row["cds_id"]
        fam = _ret.label_for_row(q_row, "family", family_map)
        if not fam:
            qc["no_family"] += 1
            continue
        cand_js = atlas_by_family.get(fam, [])
        if not cand_js:
            qc["no_atlas_family"] += 1
            continue
        excluded = _ret.atlas_exclusion_mask(identity, q_row, atlas_rows, atlas_cds)
        kept_js = [j for j in cand_js if not excluded[j]]
        if len(kept_js) < min_same_family:
            qc["insufficient_atlas"] += 1
            continue
        max_id = 0.0
        n_obs = 0
        for j in kept_js:
            tid = atlas_cds[j]
            if tid == qid:
                continue
            if (qid, tid) in pident:
                n_obs += 1
                max_id = max(max_id, pident[(qid, tid)])
        qc["considered"] += 1
        if require_observed and n_obs == 0:
            qc["no_observed_m8"] += 1
            continue
        if max_id <= max_pident:
            qc["kept"] += 1
            if n_obs == 0:
                qc["kept_default_zero_id"] += 1
            out_rows.append({
                "cds_id": qid,
                "primary_family_label": fam,
                "max_same_family_aa_id": f"{max_id:.4f}",
                "n_same_family_atlas_after_mask": str(len(kept_js)),
                "n_m8_same_family_hits": str(n_obs),
                "id_source": "observed" if n_obs > 0 else "default_zero",
                "split_policy": "leave_genus",
                "identity_setting": identity,
            })
        else:
            qc["filtered_high_id"] += 1
    return out_rows, dict(qc)


def write_histogram(slice_rows: list[dict[str, str]], path: Path) -> None:
    bins = [(0, 10), (10, 20), (20, 30), (30, 40), (40, 50), (50, 101)]
    counts = Counter()
    for r in slice_rows:
        v = float(r["max_same_family_aa_id"])
        for lo, hi in bins:
            if lo <= v < hi:
                counts[f"{lo}-{hi}"] += 1
                break
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["bin", "n"])
        for lo, hi in bins:
            w.writerow([f"{lo}-{hi}", counts[f"{lo}-{hi}"]])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--protein-faa", type=Path, default=Path("phase0/cds/protein_sequences.faa"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_leave_genus_members.tsv"))
    p.add_argument("--split-policy", default="leave_genus")
    p.add_argument("--query-split", default="query")
    p.add_argument("--identity", default="hard")
    p.add_argument("--max-pident", type=float, default=40.0)
    p.add_argument("--min-same-family-atlas", type=int, default=5)
    p.add_argument("--min-family-atlas", type=int, default=5)
    p.add_argument("--mmseqs", default=None)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--max-seqs", type=int, default=1000,
                   help="MMseqs easy-search --max-seqs (raise to reduce missing pairs).")
    p.add_argument("--require-observed-pident", action="store_true",
                   help="Drop queries with no same-family m8 hit (no default-zero id).")
    p.add_argument("--pident-m8", type=Path, default=None,
                   help="Reuse existing easy-search m8; skip mmseqs if set.")
    p.add_argument("--work-dir", type=Path, default=Path("phase0/tmp/remote_family_mmseqs"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/remote_family_query_slice.tsv"))
    p.add_argument("--histogram", type=Path,
                   default=Path("phase0/reports/remote_family_id_histogram.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    rows = _ret.load_rows(args.metadata)
    family_map = _ret.load_family_label_map(args.family_labels)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}
    split_col = _ret.SPLIT_COLUMNS[args.split_policy]

    member_ids = _ret.load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    atlas_idx = [
        i for i in atlas_idx
        if _ret.label_for_row(rows[i], "family", family_map)
    ]
    atlas_idx = _ret.filter_atlas_by_label_count(
        atlas_idx, rows, "family", family_map, args.min_family_atlas,
    )

    query_idx = [
        i for i, r in enumerate(rows)
        if r.get("eligible") == "True"
        and r.get(split_col) == args.query_split
        and _ret.label_for_row(r, "family", family_map)
    ]
    LOG.info("N_in atlas_family=%d query_family=%d", len(atlas_idx), len(query_idx))

    if not args.protein_faa.is_file():
        LOG.error("missing %s", args.protein_faa)
        return 1

    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    q_ids = {rows[i]["cds_id"] for i in query_idx}
    a_ids = {rows[i]["cds_id"] for i in atlas_idx}
    q_faa = work / "query_family.faa"
    a_faa = work / "atlas_family.faa"
    nq = write_subset_faa(args.protein_faa, q_ids, q_faa)
    na = write_subset_faa(args.protein_faa, a_ids, a_faa)
    LOG.info("wrote fasta query=%d atlas=%d", nq, na)
    if nq == 0 or na == 0:
        LOG.error("empty FASTA subsets")
        return 1

    m8 = args.pident_m8 or (work / "easy_search.m8")
    if args.pident_m8 is None or not m8.is_file():
        mmseqs = resolve_mmseqs(args.mmseqs)
        run_easy_search(
            mmseqs, q_faa, a_faa, m8, work / "tmp",
            threads=args.threads, max_seqs=args.max_seqs,
        )
    else:
        LOG.info("reusing pident m8: %s", m8)

    pident = load_pident_pairs(m8)
    LOG.info("pident pairs loaded: %d", len(pident))

    slice_rows, qc = select_remote_queries(
        rows=rows,
        family_map=family_map,
        atlas_idx=atlas_idx,
        query_idx=query_idx,
        pident=pident,
        max_pident=args.max_pident,
        min_same_family=args.min_same_family_atlas,
        identity=args.identity,
        require_observed=args.require_observed_pident,
    )
    n_zero = sum(1 for r in slice_rows if float(r["max_same_family_aa_id"]) <= 1e-12)
    frac_zero = n_zero / len(slice_rows) if slice_rows else float("nan")
    LOG.info("QC filters: %s", qc)
    LOG.info(
        "N_out slice=%d (max_pident≤%.1f); zero-id fraction=%.3f (%d)",
        len(slice_rows), args.max_pident, frac_zero, n_zero,
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "cds_id", "primary_family_label", "max_same_family_aa_id",
        "n_same_family_atlas_after_mask", "n_m8_same_family_hits", "id_source",
        "split_policy", "identity_setting",
    ]
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(slice_rows)

    write_histogram(slice_rows, args.histogram)

    meta = args.output.with_suffix(".provenance.json")
    import json
    meta.write_text(json.dumps({
        "generated": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "max_pident": args.max_pident,
        "identity": args.identity,
        "max_seqs": args.max_seqs,
        "require_observed_pident": args.require_observed_pident,
        "qc": qc,
        "n_slice": len(slice_rows),
        "n_zero_id": n_zero,
        "frac_zero_id": frac_zero,
        "m8": str(m8),
    }, indent=2) + "\n")
    print(f"wrote {args.output} n={len(slice_rows)} frac_zero_id={frac_zero:.3f}")
    if len(slice_rows) < 100:
        LOG.warning("slice is small (n=%d); check power / filters", len(slice_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
