#!/usr/bin/env python3
"""Workstream C: BLAST (+ DIAMOND-ultra) ceiling search on DIAMOND gaps.

Primary cohort: confirmation gaps with phenotype ``no_raw_alignment``.
Reuses Phase2 DIAMOND postmask / majority-vote / bitscore+qcov gates from
``57_run_phase2_diamond`` — no softer BLAST-only voting.

Does not authorize MoE Pass or DIAMOND_MoE_BC3.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.broad_rules import NON_EVAL_LABELS  # noqa: E402
from lib.phase2_annotator_config import (  # noqa: E402
    DEFAULT_MIN_BITSCORE,
    DEFAULT_MIN_QUERY_COVER,
    TOPK,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("blast_gap_ceiling")

CLUSTER_COL = {
    "easy": None,
    "medium": "cluster_90",
    "hard": "cluster_70",
    "very_hard": "cluster_50",
}


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


d57 = _load_mod("phase2_diamond57", _HERE / "57_run_phase2_diamond.py")
d56 = _load_mod("gap_niche56", _HERE / "56_gap_niche_enrichment.py")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _which(bin_name: str, explicit: Path | None = None) -> Path:
    if explicit and explicit.is_file():
        return explicit
    found = shutil.which(bin_name)
    if found:
        return Path(found)
    home = Path.home() / "bin" / bin_name
    if home.is_file():
        return home
    raise FileNotFoundError(f"{bin_name} not found; pass --{bin_name}")


def load_gap_ids(path: Path) -> list[str]:
    ids = []
    for r in _rows(path):
        qid = (r.get("cds_id") or r.get("query_cds_id") or "").strip()
        if qid:
            ids.append(qid)
    return ids


def select_cohort(
    gap_ids: list[str],
    phenotypes: dict[str, str],
    *,
    primary_only: bool,
    phenotype: str = "no_raw_alignment",
) -> tuple[list[str], dict]:
    if not primary_only:
        return gap_ids, {
            "mode": "all_gaps",
            "n": len(gap_ids),
            "n_with_phenotype": sum(1 for q in gap_ids if phenotypes.get(q)),
        }
    selected = [q for q in gap_ids if phenotypes.get(q) == phenotype]
    return selected, {
        "mode": "primary_phenotype",
        "phenotype": phenotype,
        "n": len(selected),
        "n_gap_total": len(gap_ids),
        "n_missing_phenotype": sum(1 for q in gap_ids if q not in phenotypes),
    }


def build_development_atlas(
    meta: list[dict[str, str]],
    panel: list[dict[str, str]],
) -> list[str]:
    role_by = {r["genome_id"]: r.get("phase2_role", "") for r in panel}
    return [
        r["cds_id"]
        for r in meta
        if r.get("eligible") == "True"
        and role_by.get(r.get("genome_id", "")) == "development"
        and (r.get("cds_id") or "").strip()
    ]


def normalize_sseqid(sid: str) -> str:
    """Strip common NCBI prefixes so sseqid joins Phase2 cds_id atlas_set."""
    s = (sid or "").strip()
    if not s:
        return s
    # lcl|cds_id  or  ref|ACCESSION|  or  gb|...|
    for prefix in ("lcl|", "ref|", "gb|", "emb|", "dbj|", "sp|", "tr|"):
        if s.startswith(prefix):
            rest = s[len(prefix):]
            s = rest.split("|")[0] if rest else s
            break
    return s.split()[0]


def parse_hits_normalized(path: Path) -> dict[str, list[tuple[str, float, float]]]:
    """Like 57.parse_diamond_hits but normalize subject IDs for atlas join."""
    raw = d57.parse_diamond_hits(path)
    out: dict[str, list[tuple[str, float, float]]] = {}
    for qid, hits in raw.items():
        merged: dict[str, tuple[float, float]] = {}
        for sid, bits, qcov in hits:
            nid = normalize_sseqid(sid)
            prev = merged.get(nid)
            if prev is None or bits > prev[0]:
                merged[nid] = (bits, qcov)
        out[qid] = [
            (sid, bits, qcov)
            for sid, (bits, qcov) in sorted(
                merged.items(), key=lambda item: (-item[1][0], item[0]),
            )
        ]
    return out


def assert_atlas_join(
    raw_hits: dict[str, list[tuple[str, float, float]]],
    atlas_set: set[str],
) -> dict:
    """Fail closed if hits exist but none join atlas (false empty ceiling)."""
    n_hit_rows = sum(len(v) for v in raw_hits.values())
    n_joinable = 0
    for hits in raw_hits.values():
        for sid, _, _ in hits:
            if sid in atlas_set:
                n_joinable += 1
    info = {
        "n_hit_rows": n_hit_rows,
        "n_joinable_sseqid": n_joinable,
        "join_ok": n_hit_rows == 0 or n_joinable > 0,
    }
    if n_hit_rows > 0 and n_joinable == 0:
        raise RuntimeError(
            "BLAST/DIAMOND hits present but zero sseqid ∈ atlas_set — "
            "ID hygiene failure (false empty ceiling). Check makeblastdb "
            "parse_seqids / subject ID prefixes."
        )
    return info


def run_makeblastdb(makeblastdb: Path, faa: Path, db_prefix: Path) -> None:
    db_prefix.parent.mkdir(parents=True, exist_ok=True)
    # Do NOT use -parse_seqids: plain >cds_id headers must remain joinable
    # to atlas_set. -parse_seqids often emits lcl|… sseqids that fail postmask.
    cmd = [
        str(makeblastdb), "-in", str(faa), "-dbtype", "prot",
        "-out", str(db_prefix),
    ]
    LOG.info("running: %s", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        LOG.error("stderr: %s", (r.stderr or "")[-2000:])
        raise RuntimeError(f"makeblastdb failed ({r.returncode})")


def run_blastp(
    blastp: Path,
    query_faa: Path,
    db_prefix: Path,
    out_tsv: Path,
    *,
    threads: int,
    max_target_seqs: int,
    evalue: float,
) -> float:
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(blastp),
        "-query", str(query_faa),
        "-db", str(db_prefix),
        "-out", str(out_tsv),
        "-outfmt", "6 qseqid sseqid bitscore qcovhsp",
        "-max_target_seqs", str(max_target_seqs),
        "-num_threads", str(threads),
        "-evalue", str(evalue),
    ]
    LOG.info("running: %s", " ".join(cmd))
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - t0
    if r.returncode != 0:
        LOG.error("stderr: %s", (r.stderr or "")[-2000:])
        raise RuntimeError(f"blastp failed ({r.returncode})")
    return elapsed


def run_atlas_join_smoke(
    blastp: Path,
    db_prefix: Path,
    *,
    atlas_ids: list[str],
    atlas_set: set[str],
    seqs: dict[str, str],
    workdir: Path,
    threads: int,
) -> dict:
    """BLAST a few atlas members vs the atlas DB; require joinable sseqids.

    Prevents a false empty ceiling when the primary cohort also has zero hits
    (biology) but makeblastdb/ID hygiene is actually broken.
    """
    smoke_ids = [i for i in atlas_ids if i in seqs][:10]
    if len(smoke_ids) < 3:
        raise RuntimeError(
            f"atlas join smoke needs ≥3 atlas sequences with FAA; got {len(smoke_ids)}"
        )
    smoke_faa = workdir / "atlas_join_smoke.faa"
    smoke_hits = workdir / "atlas_join_smoke_hits.tsv"
    d57._write_fasta(smoke_faa, smoke_ids, seqs)
    run_blastp(
        blastp, smoke_faa, db_prefix, smoke_hits,
        threads=max(1, min(threads, 8)),
        max_target_seqs=5,
        evalue=1e-3,
    )
    raw = parse_hits_normalized(smoke_hits)
    info = assert_atlas_join(raw, atlas_set)
    info["n_smoke_queries"] = len(smoke_ids)
    info["n_smoke_queries_with_hits"] = sum(1 for q in smoke_ids if raw.get(q))
    if info["n_joinable_sseqid"] < 1 or info["n_smoke_queries_with_hits"] < 1:
        raise RuntimeError(
            "atlas join smoke failed: atlas self-BLAST produced no joinable "
            f"sseqid (info={info}). Refusing to run gap ceiling."
        )
    LOG.info(
        "atlas_join_smoke ok: queries=%d with_hits=%d joinable=%d",
        info["n_smoke_queries"],
        info["n_smoke_queries_with_hits"],
        info["n_joinable_sseqid"],
    )
    return info


def run_diamond_ultra(
    diamond: Path,
    query_faa: Path,
    atlas_faa: Path,
    workdir: Path,
    out_tsv: Path,
    *,
    threads: int,
    max_target_seqs: int,
) -> float:
    workdir.mkdir(parents=True, exist_ok=True)
    db = workdir / "atlas_db"
    cmd_db = [
        str(diamond), "makedb", "--in", str(atlas_faa), "--db", str(db),
        "--threads", str(threads),
    ]
    LOG.info("running: %s", " ".join(cmd_db))
    r = subprocess.run(cmd_db, capture_output=True, text=True)
    if r.returncode != 0:
        LOG.error("stderr: %s", (r.stderr or "")[-2000:])
        raise RuntimeError(f"diamond makedb failed ({r.returncode})")
    out_tsv.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(diamond), "blastp",
        "--db", str(db), "--query", str(query_faa),
        "--out", str(out_tsv),
        "--outfmt", "6", "qseqid", "sseqid", "bitscore", "qcovhsp",
        "--max-target-seqs", str(max_target_seqs),
        "--threads", str(threads),
        "--ultra-sensitive",
    ]
    LOG.info("running: %s", " ".join(cmd))
    t0 = time.time()
    r = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - t0
    if r.returncode != 0:
        LOG.error("stderr: %s", (r.stderr or "")[-2000:])
        raise RuntimeError(f"diamond ultra blastp failed ({r.returncode})")
    return elapsed


def hits_to_predictions(
    *,
    query_ids: list[str],
    raw_hits: dict[str, list[tuple[str, float, float]]],
    rows_by_id: dict[str, dict[str, str]],
    atlas_set: set[str],
    cluster_col: str | None,
    method: str,
    phenotypes: dict[str, str],
    topk: int = TOPK,
    exclude_same_genus: bool = False,
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict]:
    """Apply 57 postmask + MV; return (per_query, predictions, stats)."""
    per_query: list[dict[str, str]] = []
    predictions: list[dict[str, str]] = []
    n_with_raw = 0
    n_gap = 0
    n_call = 0
    for qid in query_ids:
        qrow = rows_by_id.get(qid) or {}
        raw = raw_hits.get(qid, [])
        if raw:
            n_with_raw += 1
        kept, n_excl, n_valid = d57.postmask_topk(
            raw,
            qid=qid,
            rows_by_id=rows_by_id,
            atlas_set=atlas_set,
            cluster_col=cluster_col,
            exclude_same_genus=exclude_same_genus,
            topk=topk,
        )
        pred, purity = d57.majority_label(kept, rows_by_id)
        top_bits = kept[0][1] if kept else 0.0
        top_qcov = kept[0][2] if kept else 0.0
        abstain = int(n_valid < topk or not pred)
        is_gap = int(
            abstain
            or n_valid < topk
            or top_bits < DEFAULT_MIN_BITSCORE
            or top_qcov < DEFAULT_MIN_QUERY_COVER
        )
        if is_gap:
            n_gap += 1
        # Traditional fill call = cleared 57 gap gates (is_gap==0), not soft abstain alone
        if not is_gap and pred:
            n_call += 1
        true = qrow.get("broad_label", "")
        base = {
            "query_cds_id": qid,
            "cds_id": qid,
            "genome_id": qrow.get("genome_id", ""),
            "genus": qrow.get("genus", ""),
            "n_raw_hits": str(len(raw)),
            "n_excluded": str(n_excl),
            "n_postmask_neighbors": str(n_valid),
            "top_bitscore": f"{top_bits:.4f}",
            "bitscore": f"{top_bits:.4f}",
            "query_cover": f"{top_qcov:.6f}",
            "qcov": f"{top_qcov:.6f}",
            "true_broad_label": true,
            "predicted_broad_label": pred,
            "topk_broad_purity": f"{purity:.6f}",
            "confidence_score": f"{purity:.6f}",
            "abstain": str(abstain),
            "is_gap": str(is_gap),
            "method": method,
            "gap_phenotype_diamond": phenotypes.get(qid, ""),
            "identity_setting": "hard",
            "split_policy": "confirmation_atlas_development",
            "correct_broad": (
                "1" if pred and true and pred == true
                and true not in NON_EVAL_LABELS and not is_gap
                else "0"
            ),
        }
        per_query.append(base)
        predictions.append(dict(base))
    stats = {
        "n_queries": len(query_ids),
        "n_with_raw_hit": n_with_raw,
        "n_no_raw_hit": len(query_ids) - n_with_raw,
        "hit_rate": (n_with_raw / len(query_ids)) if query_ids else 0.0,
        "no_hit_rate": (
            (len(query_ids) - n_with_raw) / len(query_ids) if query_ids else 0.0
        ),
        "n_called": n_call,
        "n_still_gap": n_gap,
    }
    return per_query, predictions, stats


def _write_tsv(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        return
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--gap-ids", type=Path, required=True)
    p.add_argument("--diamond-per-query", type=Path, required=True,
                   help="Confirmation DIAMOND per-query (phenotype source)")
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument("--protein-faa", type=Path, required=True)
    p.add_argument("--panel", type=Path, required=True)
    p.add_argument("--atlas-members", type=Path, default=None,
                   help="Optional one-id-per-line atlas; else build from panel role")
    p.add_argument("--workdir", type=Path,
                   default=Path("phase0/.scratch/blast_gap_ceiling"))
    p.add_argument("--out-dir", type=Path,
                   default=Path("phase0/retrieval_phase2/gap_ceiling"))
    p.add_argument("--cohort", choices=("primary", "all_gaps"), default="primary")
    p.add_argument("--primary-phenotype", default="no_raw_alignment")
    p.add_argument("--run-blast", action="store_true", default=True)
    p.add_argument("--no-run-blast", action="store_false", dest="run_blast")
    p.add_argument("--run-diamond-ultra", action="store_true", default=True)
    p.add_argument("--no-run-diamond-ultra", action="store_false",
                   dest="run_diamond_ultra")
    p.add_argument("--threads", type=int, default=32)
    p.add_argument("--max-target-seqs", type=int, default=1000)
    p.add_argument("--evalue", type=float, default=1e-3)
    p.add_argument("--blastp", type=Path, default=None)
    p.add_argument("--makeblastdb", type=Path, default=None)
    p.add_argument("--diamond", type=Path, default=None)
    p.add_argument("--identity", choices=tuple(CLUSTER_COL), default="hard")
    p.add_argument("--reuse-blast-hits", type=Path, default=None,
                   help="Skip blastp; parse this tabular hits file")
    p.add_argument("--reuse-diamond-ultra-hits", type=Path, default=None)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (
        args.gap_ids, args.diamond_per_query, args.metadata, args.protein_faa, args.panel,
    ):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    gap_ids = load_gap_ids(args.gap_ids)
    phenotypes = d56._load_diamond_phenotypes(str(args.diamond_per_query))
    query_ids, cohort_info = select_cohort(
        gap_ids, phenotypes,
        primary_only=(args.cohort == "primary"),
        phenotype=args.primary_phenotype,
    )
    if not query_ids:
        LOG.error("empty cohort after phenotype filter")
        return 1
    LOG.info("cohort=%s n=%d", cohort_info.get("mode"), len(query_ids))

    meta = _rows(args.metadata)
    rows_by_id = {r["cds_id"]: r for r in meta if r.get("cds_id")}
    panel = _rows(args.panel)
    if args.atlas_members and args.atlas_members.is_file():
        atlas_ids = [
            line.strip().split()[0]
            for line in args.atlas_members.read_text().splitlines()
            if line.strip() and not line.lower().startswith("cds")
        ]
    else:
        atlas_ids = build_development_atlas(meta, panel)
    atlas_set = set(atlas_ids)
    if len(atlas_set) < 100:
        LOG.error("too few atlas members (%d)", len(atlas_set))
        return 1

    cluster_col = CLUSTER_COL[args.identity]
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    seqs = d57._load_fasta(args.protein_faa)
    query_faa = args.workdir / "queries.faa"
    atlas_faa = args.workdir / "atlas.faa"
    d57._write_fasta(query_faa, query_ids, seqs)
    d57._write_fasta(atlas_faa, atlas_ids, seqs)

    side: dict = {
        "claim": "blast_gap_ceiling",
        "workstream": "C",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "cohort": cohort_info,
        "atlas_policy": (
            "atlas_members_file"
            if args.atlas_members and args.atlas_members.is_file()
            else "57_eligible_development"
        ),
        "n_atlas": len(atlas_set),
        "atlas_members_path": (
            str(args.atlas_members)
            if args.atlas_members and args.atlas_members.is_file()
            else None
        ),
        "topk": TOPK,
        "min_bitscore": DEFAULT_MIN_BITSCORE,
        "min_query_cover": DEFAULT_MIN_QUERY_COVER,
        "identity": args.identity,
        "max_target_seqs": args.max_target_seqs,
        "product_pass_authorized": False,
        "moe_as_default_gap_filler": False,
        "claim_boundary": (
            "Workstream C sequence-search ceiling on DIAMOND gaps. "
            "Does not authorize MoE Pass or DIAMOND_MoE_BC3. "
            "Same postmask/MV rules as Phase2 DIAMOND (57)."
        ),
        "forbidden": [
            "moe_product_pass",
            "DIAMOND_MoE_BC3",
            "softer_blast_voting",
            "treat_postmask_shortfall_as_diamond_speed_failure",
        ],
        "inputs": {
            "gap_ids_sha256": file_sha256(args.gap_ids),
            "diamond_per_query_sha256": file_sha256(args.diamond_per_query),
            "metadata_sha256": file_sha256(args.metadata),
            "protein_faa_sha256": file_sha256(args.protein_faa),
            "panel_sha256": file_sha256(args.panel),
        },
        "arms": {},
    }

    if args.run_blast:
        hits_path = args.reuse_blast_hits or (args.workdir / "blastp_hits.tsv")
        elapsed = None
        if args.reuse_blast_hits is None or not hits_path.is_file():
            makeblastdb = _which("makeblastdb", args.makeblastdb)
            blastp = _which("blastp", args.blastp)
            db_prefix = args.workdir / "blast_db" / "atlas"
            run_makeblastdb(makeblastdb, atlas_faa, db_prefix)
            smoke = run_atlas_join_smoke(
                blastp, db_prefix,
                atlas_ids=atlas_ids,
                atlas_set=atlas_set,
                seqs=seqs,
                workdir=args.workdir,
                threads=args.threads,
            )
            elapsed = run_blastp(
                blastp, query_faa, db_prefix, hits_path,
                threads=args.threads, max_target_seqs=args.max_target_seqs,
                evalue=args.evalue,
            )
            side["arms"]["BLAST_gap"] = {
                "blastp": str(blastp),
                "makeblastdb": str(makeblastdb),
                "evalue": args.evalue,
                "wall_seconds": elapsed,
                "atlas_join_smoke": smoke,
            }
        else:
            LOG.info("reusing BLAST hits %s", hits_path)
            side["arms"]["BLAST_gap"] = {"reuse_hits": str(hits_path)}

        raw = parse_hits_normalized(hits_path)
        join_info = assert_atlas_join(raw, atlas_set)
        pq, preds, stats = hits_to_predictions(
            query_ids=query_ids,
            raw_hits=raw,
            rows_by_id=rows_by_id,
            atlas_set=atlas_set,
            cluster_col=cluster_col,
            method="BLAST_gap",
            phenotypes=phenotypes,
        )
        _write_tsv(args.out_dir / "BLAST_gap_per_query.tsv", pq)
        _write_tsv(args.out_dir / "BLAST_gap_predictions.tsv", preds)
        side["arms"]["BLAST_gap"] = {
            **(side["arms"].get("BLAST_gap") or {}),
            **stats,
            "atlas_join": join_info,
            "hits_sha256": file_sha256(hits_path),
            "predictions_sha256": file_sha256(
                args.out_dir / "BLAST_gap_predictions.tsv"
            ),
        }
        LOG.info("BLAST_gap hit_rate=%.3f called=%d", stats["hit_rate"], stats["n_called"])

    if args.run_diamond_ultra:
        hits_path = args.reuse_diamond_ultra_hits or (
            args.workdir / "diamond_ultra_hits.tsv"
        )
        if args.reuse_diamond_ultra_hits is None or not hits_path.is_file():
            diamond = d57._diamond_bin(args.diamond)
            elapsed = run_diamond_ultra(
                diamond, query_faa, atlas_faa, args.workdir / "diamond_ultra",
                hits_path, threads=args.threads,
                max_target_seqs=args.max_target_seqs,
            )
            side["arms"]["DIAMOND_ultra_gap"] = {
                "diamond": str(diamond),
                "mode": "ultra-sensitive",
                "wall_seconds": elapsed,
            }
        else:
            LOG.info("reusing DIAMOND-ultra hits %s", hits_path)
            side["arms"]["DIAMOND_ultra_gap"] = {"reuse_hits": str(hits_path)}

        raw = parse_hits_normalized(hits_path)
        join_info = assert_atlas_join(raw, atlas_set)
        pq, preds, stats = hits_to_predictions(
            query_ids=query_ids,
            raw_hits=raw,
            rows_by_id=rows_by_id,
            atlas_set=atlas_set,
            cluster_col=cluster_col,
            method="DIAMOND_ultra_gap",
            phenotypes=phenotypes,
        )
        _write_tsv(args.out_dir / "DIAMOND_ultra_gap_per_query.tsv", pq)
        _write_tsv(args.out_dir / "DIAMOND_ultra_gap_predictions.tsv", preds)
        side["arms"]["DIAMOND_ultra_gap"] = {
            **(side["arms"].get("DIAMOND_ultra_gap") or {}),
            **stats,
            "atlas_join": join_info,
            "hits_sha256": file_sha256(hits_path),
            "predictions_sha256": file_sha256(
                args.out_dir / "DIAMOND_ultra_gap_predictions.tsv"
            ),
        }
        LOG.info(
            "DIAMOND_ultra_gap hit_rate=%.3f called=%d",
            stats["hit_rate"], stats["n_called"],
        )

    # Query ID list for compare
    (args.out_dir / "cohort_query_ids.tsv").write_text(
        "cds_id\n" + "\n".join(query_ids) + "\n"
    )
    pheno_rows = [
        {"cds_id": q, "gap_phenotype": phenotypes.get(q, "")} for q in query_ids
    ]
    _write_tsv(args.out_dir / "cohort_phenotypes.tsv", pheno_rows)

    prov_path = args.out_dir / "blast_gap_ceiling.provenance.json"
    prov_path.write_text(json.dumps(side, indent=2, sort_keys=True) + "\n")
    LOG.info("wrote %s", prov_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
