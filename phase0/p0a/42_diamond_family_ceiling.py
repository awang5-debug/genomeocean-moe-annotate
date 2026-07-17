#!/usr/bin/env python3
"""DIAMOND family sequence-search reference (legacy filename: ceiling).

Scores DIAMOND, F7, and BC3_aa on one exact query-ID intersection under the
same leave_genus family atlas (minimum family support 5) and hard exclusions.
DIAMOND over-fetches targets before masking and records post-mask diagnostics.
G3 is descriptive and is not a MoE Pass condition.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.paired_stats import bootstrap_delta  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402

_spec = importlib.util.spec_from_file_location("ret08", _HERE / "08_retrieval.py")
assert _spec and _spec.loader
_ret = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ret)

LOG = logging.getLogger("diamond_family_reference")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _view(row: dict[str, str]) -> str:
    return row.get("feature_view") or row.get("baseline_name", "")


def _retrieval_maps(
    path: Path, f7_view: str, bc3_view: str, identity: str,
    expected_commit: str | None = None,
) -> dict[str, dict[str, dict[str, float]]]:
    out: dict[str, dict[str, dict[str, float]]] = {
        f7_view: {}, bc3_view: {},
    }
    for row in _rows(path):
        view = _view(row)
        if view not in out or row.get("identity_setting") != identity:
            continue
        if row.get("split_policy") != "leave_genus":
            continue
        if row.get("label_field", "family") != "family":
            continue
        if expected_commit is not None and row.get("code_commit") != expected_commit:
            raise ValueError(
                f"stale per-query code commit for {row.get('query_cds_id', '')}"
            )
        qid = row.get("query_cds_id", "")
        if not qid or row.get("hit_at_10", "") == "":
            continue
        rr = float(row.get("rr_first_hit") or 0)
        raw_rank = row.get("rank_first_hit", "")
        rank = int(raw_rank) if raw_rank else (
            int(round(1.0 / rr)) if rr > 0 else None
        )
        out[view][qid] = {
            "hit": float(row["hit_at_10"]),
            "precision": float(row.get("precision_at_10") or 0),
            "rr_at_10": rr if rank is not None and rank <= 10 else 0.0,
        }
    return out


def _load_fasta(path: Path) -> dict[str, str]:
    seqs: dict[str, str] = {}
    name = None
    chunks: list[str] = []
    with open(path) as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(">"):
                if name is not None:
                    seqs[name] = "".join(chunks)
                name = line[1:].split()[0]
                chunks = []
            else:
                chunks.append(line)
    if name is not None:
        seqs[name] = "".join(chunks)
    return seqs


def _write_fasta(path: Path, ids: list[str], seqs: dict[str, str]) -> None:
    with open(path, "w") as f:
        for cid in ids:
            if cid not in seqs:
                raise KeyError(f"protein sequence missing for {cid}")
            f.write(f">{cid}\n")
            seq = seqs[cid]
            for pos in range(0, len(seq), 60):
                f.write(seq[pos:pos + 60] + "\n")


def _diamond_path(explicit: Path | None) -> Path:
    if explicit and explicit.is_file():
        return explicit
    found = shutil.which("diamond")
    if found:
        return Path(found)
    candidate = Path.home() / "bin" / "diamond"
    if candidate.is_file():
        return candidate
    raise FileNotFoundError("DIAMOND not found; pass --diamond")


def _parse_hits(path: Path) -> dict[str, list[str]]:
    scores: dict[str, dict[str, float]] = {}
    with open(path) as f:
        for line in f:
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 3:
                continue
            qid, sid, raw_bitscore = fields[:3]
            try:
                bitscore = float(raw_bitscore)
            except ValueError:
                continue
            scores.setdefault(qid, {})
            scores[qid][sid] = max(scores[qid].get(sid, float("-inf")), bitscore)
    return {
        qid: [
            sid for sid, _ in sorted(
                target_scores.items(), key=lambda item: (-item[1], item[0]),
            )
        ]
        for qid, target_scores in scores.items()
    }


def postmask_topk(
    raw_targets: list[str],
    *,
    qid: str,
    rows_by_id: dict[str, dict[str, str]],
    atlas_set: set[str],
    cluster_col: str | None,
    topk: int,
) -> tuple[list[str], int, int]:
    qrow = rows_by_id[qid]
    qcluster = qrow.get(cluster_col, "") if cluster_col else ""
    kept: list[str] = []
    excluded = 0
    n_valid = 0
    for sid in raw_targets:
        if sid not in atlas_set or sid == qid:
            excluded += 1
            continue
        if (
            cluster_col and qcluster
            and rows_by_id[sid].get(cluster_col, "") == qcluster
        ):
            excluded += 1
            continue
        n_valid += 1
        if len(kept) < topk:
            kept.append(sid)
    return kept, excluded, n_valid


def _aggregate(per_query: dict[str, dict[str, float]], qids: list[str]) -> dict:
    return {
        "n": len(qids),
        "hit_at_10": sum(per_query[q]["hit"] for q in qids) / len(qids),
        "precision_at_10": sum(per_query[q]["precision"] for q in qids) / len(qids),
        "mrr_at_10": sum(per_query[q]["rr_at_10"] for q in qids) / len(qids),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--protein-faa", type=Path, default=Path("phase0/cds/protein_sequences.faa"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_leave_genus_members.tsv"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--retrieval-per-query", type=Path, required=True)
    p.add_argument("--g1-json", type=Path,
                   default=Path("phase0/reports/geometry_retrieval_summary.json"))
    p.add_argument("--f7-view", default="F7")
    p.add_argument("--bc3-view", default="BC3_aa")
    p.add_argument("--identity", choices=("easy", "medium", "hard", "very_hard"),
                   default="hard")
    p.add_argument("--min-family-atlas", type=int, default=5)
    p.add_argument("--topk", type=int, default=10)
    p.add_argument("--max-target-seqs", type=int, default=1000)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--diamond", type=Path, default=None)
    p.add_argument("--workdir", type=Path, default=Path("phase0/diamond/reference_g3"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/diamond_family_ceiling.md"))
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.topk != 10:
        LOG.error("Phase 1C G3 is locked to --topk 10")
        return 1
    if args.max_target_seqs < 100:
        LOG.error("--max-target-seqs must be >=100; use 500–1000 after masking")
        return 1

    rows = _ret.load_rows(args.metadata)
    code_commit = git_head_sha(_HERE.parents[1]) or ""
    if not args.g1_json.is_file():
        LOG.error("missing G1 sidecar %s", args.g1_json)
        return 1
    g1 = json.loads(args.g1_json.read_text())
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    if (
        g1.get("claim") != "G1"
        or not g1.get("complete")
        or g1.get("code_commit") != code_commit
        or g1.get("panel_fingerprint_sha256") != panel_fingerprint
        or g1.get("split") != "leave_genus"
        or g1.get("identity") != args.identity
    ):
        LOG.error("G1 sidecar is stale, incomplete, or configuration-incompatible")
        return 1
    rows_by_id = {r["cds_id"]: r for r in rows}
    row_index = {r["cds_id"]: i for i, r in enumerate(rows)}
    family_map = _ret.load_family_label_map(args.family_labels)
    retrieval_rows = [
        row for row in _rows(args.retrieval_per_query)
        if _view(row) in {args.f7_view, args.bc3_view}
        and row.get("identity_setting") == args.identity
        and row.get("label_field", "family") == "family"
        and row.get("split_policy") == "leave_genus"
    ]
    if not retrieval_rows or any(
        row.get("code_commit") != code_commit
        or row.get("panel_fingerprint_sha256") != panel_fingerprint
        for row in retrieval_rows
    ):
        LOG.error("retrieval per-query provenance is stale or incomplete")
        return 1
    atlas_paths = {
        row.get("atlas_ids_path", "") for row in retrieval_rows
        if row.get("atlas_ids_path")
    }
    atlas_hashes = {
        row.get("atlas_set_sha256", "") for row in retrieval_rows
        if row.get("atlas_set_sha256")
    }
    if len(atlas_paths) != 1 or len(atlas_hashes) != 1:
        LOG.error("retrieval rows lack one exact shared atlas-ID artifact/hash")
        return 1
    retrieval_atlas_path = Path(next(iter(atlas_paths)))
    if not retrieval_atlas_path.is_file():
        LOG.error("missing retrieval atlas-ID artifact %s", retrieval_atlas_path)
        return 1
    retrieval_atlas_ids = {
        line.strip() for line in retrieval_atlas_path.read_text().splitlines()
        if line.strip() and line.strip() != "cds_id"
    }
    observed_atlas_hash = hashlib.sha256(
        ("\n".join(sorted(retrieval_atlas_ids)) + "\n").encode()
    ).hexdigest()
    if observed_atlas_hash != next(iter(atlas_hashes)):
        LOG.error("retrieval atlas-ID artifact hash mismatch")
        return 1
    members = [
        cid for cid in _ret.load_member_ids(args.atlas_members)
        if cid in row_index and cid in retrieval_atlas_ids
    ]
    atlas_idx = [row_index[cid] for cid in members]
    atlas_idx = [
        i for i in atlas_idx
        if _ret.label_for_row(rows[i], "family", family_map)
    ]
    # Keep every labeled candidate as a distractor. Query eligibility was
    # frozen upstream from labels with >=min_family_atlas support.
    atlas_ids = [rows[i]["cds_id"] for i in atlas_idx]
    atlas_set = set(atlas_ids)
    family = {
        cid: _ret.label_for_row(rows[i], "family", family_map)
        for cid, i in row_index.items()
    }

    try:
        retrieval = _retrieval_maps(
            args.retrieval_per_query, args.f7_view, args.bc3_view, args.identity,
            expected_commit=code_commit,
        )
    except ValueError as exc:
        LOG.error("%s", exc)
        return 1
    shared = sorted(
        set(retrieval[args.f7_view])
        & set(retrieval[args.bc3_view])
        & {
            cid for cid, label in family.items()
            if label
            and rows_by_id[cid].get("eligible") == "True"
            and rows_by_id[cid].get("split_leave_genus") == "query"
        }
    )
    if not shared:
        LOG.error("empty F7/BC3 shared query intersection")
        return 1
    atlas_family_support: dict[str, int] = {}
    for cid in atlas_ids:
        label = family.get(cid, "")
        atlas_family_support[label] = atlas_family_support.get(label, 0) + 1
    unsupported = [
        cid for cid in shared
        if atlas_family_support.get(family.get(cid, ""), 0) < args.min_family_atlas
    ]
    if unsupported:
        LOG.error("shared queries violate frozen family-support rule: %s",
                  unsupported[:5])
        return 1

    args.workdir.mkdir(parents=True, exist_ok=True)
    shared_path = args.workdir / "shared_query_ids.tsv"
    with open(shared_path, "w") as f:
        f.write("cds_id\n")
        f.writelines(f"{cid}\n" for cid in shared)
    seqs = _load_fasta(args.protein_faa)
    atlas_faa = args.workdir / "atlas.faa"
    query_faa = args.workdir / "queries.faa"
    _write_fasta(atlas_faa, atlas_ids, seqs)
    _write_fasta(query_faa, shared, seqs)
    diamond = _diamond_path(args.diamond)
    db = args.workdir / "atlas_db"
    hits_path = args.workdir / "blastp_hits.tsv"
    subprocess.run([
        str(diamond), "makedb", "--in", str(atlas_faa), "--db", str(db),
        "--threads", str(args.threads),
    ], check=True)
    subprocess.run([
        str(diamond), "blastp", "--db", str(db), "--query", str(query_faa),
        "--out", str(hits_path), "--outfmt", "6", "qseqid", "sseqid",
        "bitscore", "--max-target-seqs", str(args.max_target_seqs),
        "--threads", str(args.threads), "--sensitive",
    ], check=True)
    raw_hits = _parse_hits(hits_path)
    cluster_col = {
        "easy": None, "medium": "cluster_90", "hard": "cluster_70",
        "very_hard": "cluster_50",
    }[args.identity]

    diamond_per_query: dict[str, dict[str, float]] = {}
    diagnostics: list[dict[str, str]] = []
    for qid in shared:
        raw = raw_hits.get(qid, [])
        neighbors, n_excluded, n_valid = postmask_topk(
            raw, qid=qid, rows_by_id=rows_by_id, atlas_set=atlas_set,
            cluster_col=cluster_col, topk=args.topk,
        )
        same = [family.get(sid, "") == family[qid] for sid in neighbors]
        rank = next((i + 1 for i, flag in enumerate(same) if flag), None)
        diamond_per_query[qid] = {
            "hit": float(any(same)),
            "precision": sum(same) / args.topk,
            "rr_at_10": 1.0 / rank if rank else 0.0,
        }
        diagnostics.append({
            "query_cds_id": qid,
            "n_raw_hits": str(len(raw)),
            "n_excluded": str(n_excluded),
            "n_postmask_neighbors": str(n_valid),
            "hit_at_10": str(int(any(same))),
            "precision_at_10": f"{diamond_per_query[qid]['precision']:.6f}",
            "rr_first_hit_at_10": f"{diamond_per_query[qid]['rr_at_10']:.6f}",
        })

    diag_path = args.workdir / "diamond_per_query.tsv"
    with open(diag_path, "w", newline="") as f:
        fields = list(diagnostics[0])
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(diagnostics)

    methods = {
        "DIAMOND_blastp": diamond_per_query,
        args.f7_view: retrieval[args.f7_view],
        args.bc3_view: retrieval[args.bc3_view],
    }
    summary = {name: _aggregate(vals, shared) for name, vals in methods.items()}
    paired = {}
    for name in (args.f7_view, args.bc3_view):
        d, lo, hi = bootstrap_delta(
            [diamond_per_query[q]["hit"] for q in shared],
            [methods[name][q]["hit"] for q in shared],
        )
        paired[f"DIAMOND_minus_{name}"] = {
            "delta_hit_at_10": d, "ci_lo": lo, "ci_hi": hi,
        }
    n_short = sum(int(r["n_postmask_neighbors"]) < args.topk for r in diagnostics)
    clean = n_short == 0
    status = "complete" if clean else "incomplete_postmask_shortfall"

    lines = [
        "# DIAMOND family sequence-search reference (Phase 1C G3)",
        "",
        f"**Generated:** {utc_now()}",
        f"**Shared query IDs:** `{shared_path}`",
        f"**Setting:** leave_genus · {args.identity} · family · top-10",
        "",
        "G3 is descriptive; DIAMOND is a reference, not a ceiling.",
        "",
        "| method | n | hit@10 | precision@10 | MRR@10 |",
        "|--------|--:|-------:|-------------:|----:|",
    ]
    for name, block in summary.items():
        lines.append(
            f"| `{name}` | {block['n']} | {block['hit_at_10']:.4f} | "
            f"{block['precision_at_10']:.4f} | {block['mrr_at_10']:.4f} |"
        )
    lines.extend([
        "",
        f"- Queries with <10 post-mask neighbors: **{n_short}/{len(shared)}**",
        f"- Over-fetch: **{args.max_target_seqs}** targets/query",
        f"- Status: **{status}**",
        f"- Per-query diagnostics: `{diag_path}`",
        "",
        "Rates are observed descriptive values. Paired CIs are supplied in the JSON "
        "sidecar and should be used before comparative wording such as “outperforms.”",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    args.output.with_suffix(".json").write_text(json.dumps({
        "claim": "G3",
        "description": "DIAMOND sequence-search reference",
        "complete": clean,
        "comparable": clean,
        "powered": None,
        "status": status,
        "query_pool_aligned": True,
        "postmask_topk_clean": clean,
        "n_shared_queries": len(shared),
        "n_queries_under_topk_after_mask": n_short,
        "max_target_seqs": args.max_target_seqs,
        "min_family_atlas": args.min_family_atlas,
        "retrieval_atlas_ids": str(retrieval_atlas_path),
        "retrieval_atlas_sha256": observed_atlas_hash,
        "summary": summary,
        "paired": paired,
        "shared_query_ids": str(shared_path),
        "per_query": str(diag_path),
        "panel_fingerprint_sha256": panel_fingerprint,
        "generated_utc": utc_now(),
        "code_commit": code_commit,
    }, indent=2) + "\n")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
