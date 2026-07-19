#!/usr/bin/env python3
"""Phase 2 DIAMOND-first search for development or confirmation queries.

Builds one DIAMOND DB from the role-appropriate atlas proteins, runs blastp
with over-fetch, then post-masks self / non-atlas / same-genus (dev leave_genus)
/ same identity cluster. Writes per-query diagnostics with bitscore + qcov
(required for fail-closed gap rules) and a DIAMOND prediction TSV for
calibration/eval.

Roles (prereg):
  development  — queries + atlas from development genomes; leave_genus mask
  confirmation — queries from confirmation; atlas = all development genomes
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import shutil
import subprocess
import sys
from collections import Counter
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

LOG = logging.getLogger("phase2_diamond")

CLUSTER_COL = {
    "easy": None,
    "medium": "cluster_90",
    "hard": "cluster_70",
    "very_hard": "cluster_50",
}


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _diamond_bin(explicit: Path | None) -> Path:
    if explicit and explicit.is_file():
        return explicit
    found = shutil.which("diamond")
    if found:
        return Path(found)
    candidate = Path.home() / "bin" / "diamond"
    if candidate.is_file():
        return candidate
    raise FileNotFoundError("DIAMOND not found; pass --diamond")


def _load_fasta(path: Path) -> dict[str, str]:
    seqs: dict[str, str] = {}
    name: str | None = None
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
    missing = [cid for cid in ids if cid not in seqs]
    if missing:
        raise KeyError(f"protein sequence missing for {missing[:5]}")
    with open(path, "w") as f:
        for cid in ids:
            f.write(f">{cid}\n")
            seq = seqs[cid]
            for pos in range(0, len(seq), 60):
                f.write(seq[pos:pos + 60] + "\n")


def parse_diamond_hits(
    path: Path,
) -> dict[str, list[tuple[str, float, float]]]:
    """Return {qid: [(sid, bitscore, qcov), ...]} sorted by bitscore desc."""
    scores: dict[str, dict[str, tuple[float, float]]] = {}
    with open(path) as f:
        for line in f:
            fields = line.rstrip("\n").split("\t")
            if len(fields) < 4:
                continue
            qid, sid, raw_bits, raw_qcov = fields[:4]
            try:
                bitscore = float(raw_bits)
                qcov = float(raw_qcov) / 100.0 if float(raw_qcov) > 1.0 else float(raw_qcov)
            except ValueError:
                continue
            bucket = scores.setdefault(qid, {})
            prev = bucket.get(sid)
            if prev is None or bitscore > prev[0]:
                bucket[sid] = (bitscore, qcov)
    return {
        qid: [
            (sid, bits, qcov)
            for sid, (bits, qcov) in sorted(
                targets.items(), key=lambda item: (-item[1][0], item[0]),
            )
        ]
        for qid, targets in scores.items()
    }


def postmask_topk(
    raw: list[tuple[str, float, float]],
    *,
    qid: str,
    rows_by_id: dict[str, dict[str, str]],
    atlas_set: set[str],
    cluster_col: str | None,
    exclude_same_genus: bool,
    topk: int,
) -> tuple[list[tuple[str, float, float]], int, int]:
    """Return (kept_topk, n_excluded, n_valid_postmask)."""
    qrow = rows_by_id[qid]
    qcluster = qrow.get(cluster_col, "") if cluster_col else ""
    qgenus = qrow.get("genus", "")
    kept: list[tuple[str, float, float]] = []
    excluded = 0
    n_valid = 0
    for sid, bits, qcov in raw:
        if sid not in atlas_set or sid == qid:
            excluded += 1
            continue
        srow = rows_by_id.get(sid)
        if srow is None:
            excluded += 1
            continue
        if exclude_same_genus and qgenus and srow.get("genus", "") == qgenus:
            excluded += 1
            continue
        if cluster_col and qcluster and srow.get(cluster_col, "") == qcluster:
            excluded += 1
            continue
        n_valid += 1
        if len(kept) < topk:
            kept.append((sid, bits, qcov))
    return kept, excluded, n_valid


def majority_label(
    neighbors: list[tuple[str, float, float]],
    rows_by_id: dict[str, dict[str, str]],
) -> tuple[str, float]:
    labels = [
        rows_by_id[sid].get("broad_label", "")
        for sid, _, _ in neighbors
        if rows_by_id[sid].get("broad_label", "")
        and rows_by_id[sid].get("broad_label", "") not in NON_EVAL_LABELS
    ]
    if not labels:
        # fall back to any non-empty label
        labels = [
            rows_by_id[sid].get("broad_label", "")
            for sid, _, _ in neighbors
            if rows_by_id[sid].get("broad_label", "")
        ]
    if not labels:
        return "", 0.0
    counts = Counter(labels)
    label, n = counts.most_common(1)[0]
    return label, n / len(labels)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument("--protein-faa", type=Path, required=True)
    p.add_argument("--panel", type=Path, required=True)
    p.add_argument("--role", choices=("development", "confirmation"), required=True)
    p.add_argument("--identity", choices=tuple(CLUSTER_COL), default="hard")
    p.add_argument("--topk", type=int, default=TOPK)
    p.add_argument("--max-target-seqs", type=int, default=1000)
    p.add_argument("--threads", type=int, default=32)
    p.add_argument("--diamond", type=Path, default=None)
    p.add_argument("--workdir", type=Path, default=Path("phase0/diamond_phase2/dev"))
    p.add_argument(
        "--per-query-output", type=Path,
        default=Path("phase0/diamond_phase2/dev/diamond_per_query.tsv"),
    )
    p.add_argument(
        "--predictions-output", type=Path,
        default=Path("phase0/diamond_phase2/dev/diamond_predictions.tsv"),
    )
    p.add_argument(
        "--smoke-n-genomes", type=int, default=0,
        help="If >0, restrict to first N genomes of the query role (smoke).",
    )
    p.add_argument("--max-queries", type=int, default=0,
                   help="If >0, cap query count (debug only).")
    p.add_argument("--expected-panel-sha256", default="")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.topk != TOPK:
        LOG.error("Phase 2 is locked to topk=%d", TOPK)
        return 1
    if args.max_target_seqs < 100:
        LOG.error("--max-target-seqs must be >=100")
        return 1

    panel_sha = file_sha256(args.panel)
    if args.expected_panel_sha256 and panel_sha != args.expected_panel_sha256:
        LOG.error(
            "panel sha mismatch got=%s want=%s",
            panel_sha, args.expected_panel_sha256,
        )
        return 1

    panel_rows = _rows(args.panel)
    role_by_genome = {r["genome_id"]: r["phase2_role"] for r in panel_rows}
    if args.smoke_n_genomes > 0:
        query_role = "development" if args.role == "development" else "confirmation"
        keep = [
            r["genome_id"] for r in panel_rows if r["phase2_role"] == query_role
        ][: args.smoke_n_genomes]
        keep_set = set(keep)
        role_by_genome = {
            gid: role for gid, role in role_by_genome.items()
            if gid in keep_set or (
                args.role == "confirmation" and role == "development"
            )
        }
        if args.role == "development":
            role_by_genome = {gid: "development" for gid in keep_set}
        LOG.info("smoke genomes (%s): %s", args.role, sorted(keep_set))

    meta = _rows(args.metadata)
    rows_by_id = {r["cds_id"]: r for r in meta}
    for r in meta:
        r["_phase2_role"] = role_by_genome.get(r["genome_id"], "")

    cluster_col = CLUSTER_COL[args.identity]
    if cluster_col:
        n_missing = sum(
            1 for r in meta
            if r.get("eligible") == "True"
            and r.get("_phase2_role")
            and not (r.get(cluster_col) or "").strip()
        )
        if n_missing:
            LOG.error(
                "%d eligible role CDS missing %s — run labels/identity first",
                n_missing, cluster_col,
            )
            return 1

    if args.role == "development":
        atlas_ids = [
            r["cds_id"] for r in meta
            if r.get("eligible") == "True" and r.get("_phase2_role") == "development"
        ]
        query_ids = [
            r["cds_id"] for r in meta
            if r.get("eligible") == "True"
            and r.get("_phase2_role") == "development"
            and r.get("broad_label")
            and r.get("broad_label") not in NON_EVAL_LABELS
        ]
        exclude_same_genus = True
        split_policy = "leave_genus"
    else:
        atlas_ids = [
            r["cds_id"] for r in meta
            if r.get("eligible") == "True" and r.get("_phase2_role") == "development"
        ]
        query_ids = [
            r["cds_id"] for r in meta
            if r.get("eligible") == "True"
            and r.get("_phase2_role") == "confirmation"
            and r.get("broad_label")
            and r.get("broad_label") not in NON_EVAL_LABELS
        ]
        exclude_same_genus = False  # confirmation atlas is all development
        split_policy = "confirmation_atlas_development"

    if args.max_queries > 0:
        query_ids = query_ids[: args.max_queries]

    if not atlas_ids or not query_ids:
        LOG.error(
            "empty atlas/queries: atlas=%d queries=%d role=%s",
            len(atlas_ids), len(query_ids), args.role,
        )
        return 1

    atlas_set = set(atlas_ids)
    LOG.info(
        "role=%s atlas=%d queries=%d identity=%s exclude_same_genus=%s",
        args.role, len(atlas_ids), len(query_ids), args.identity, exclude_same_genus,
    )

    args.workdir.mkdir(parents=True, exist_ok=True)
    seqs = _load_fasta(args.protein_faa)
    atlas_faa = args.workdir / "atlas.faa"
    query_faa = args.workdir / "queries.faa"
    _write_fasta(atlas_faa, atlas_ids, seqs)
    _write_fasta(query_faa, query_ids, seqs)

    diamond = _diamond_bin(args.diamond)
    db = args.workdir / "atlas_db"
    hits_path = args.workdir / "blastp_hits.tsv"
    subprocess.run(
        [
            str(diamond), "makedb", "--in", str(atlas_faa), "--db", str(db),
            "--threads", str(args.threads),
        ],
        check=True,
    )
    subprocess.run(
        [
            str(diamond), "blastp",
            "--db", str(db), "--query", str(query_faa),
            "--out", str(hits_path),
            "--outfmt", "6", "qseqid", "sseqid", "bitscore", "qcovhsp",
            "--max-target-seqs", str(args.max_target_seqs),
            "--threads", str(args.threads),
            "--sensitive",
        ],
        check=True,
    )

    raw_hits = parse_diamond_hits(hits_path)
    code_commit = git_head_sha(_HERE.parents[1]) or ""
    per_query: list[dict[str, str]] = []
    predictions: list[dict[str, str]] = []

    for qid in query_ids:
        qrow = rows_by_id[qid]
        raw = raw_hits.get(qid, [])
        kept, n_excl, n_valid = postmask_topk(
            raw,
            qid=qid,
            rows_by_id=rows_by_id,
            atlas_set=atlas_set,
            cluster_col=cluster_col,
            exclude_same_genus=exclude_same_genus,
            topk=args.topk,
        )
        pred, purity = majority_label(kept, rows_by_id)
        # Always emit numeric bitscore/cover (0 when no post-mask neighbor)
        # so gap rules fail closed on thresholds, not on missing columns.
        top_bits = kept[0][1] if kept else 0.0
        top_qcov = kept[0][2] if kept else 0.0
        abstain = int(n_valid < args.topk or not pred)
        is_gap = int(
            abstain
            or n_valid < args.topk
            or top_bits < DEFAULT_MIN_BITSCORE
            or top_qcov < DEFAULT_MIN_QUERY_COVER
        )
        base = {
            "query_cds_id": qid,
            "cds_id": qid,
            "genome_id": qrow.get("genome_id", ""),
            "genus": qrow.get("genus", ""),
            "phase2_role": args.role,
            "n_raw_hits": str(len(raw)),
            "n_excluded": str(n_excl),
            "n_postmask_neighbors": str(n_valid),
            "top_bitscore": f"{top_bits:.4f}",
            "bitscore": f"{top_bits:.4f}",
            "query_cover": f"{top_qcov:.6f}",
            "qcov": f"{top_qcov:.6f}",
            "true_broad_label": qrow.get("broad_label", ""),
            "predicted_broad_label": pred,
            "topk_broad_purity": f"{purity:.6f}",
            "confidence_score": f"{purity:.6f}",
            "abstain": str(abstain),
            "is_gap": str(is_gap),
            "method": "DIAMOND",
            "identity_setting": args.identity,
            "split_policy": split_policy,
            "topk": str(args.topk),
            "max_target_seqs": str(args.max_target_seqs),
            "code_commit": code_commit,
            "panel_fingerprint_sha256": panel_sha,
        }
        per_query.append(base)
        predictions.append(base)

    args.per_query_output.parent.mkdir(parents=True, exist_ok=True)
    args.predictions_output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(per_query[0].keys())
    with open(args.per_query_output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(per_query)
    with open(args.predictions_output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(predictions)

    n_gap = sum(1 for r in per_query if r["is_gap"] == "1")
    n_abstain = sum(1 for r in per_query if r["abstain"] == "1")
    n_short = sum(1 for r in per_query if int(r["n_postmask_neighbors"]) < args.topk)
    sidecar = {
        "generated_utc": utc_now(),
        "code_commit": code_commit,
        "role": args.role,
        "identity": args.identity,
        "split_policy": split_policy,
        "panel_sha256": panel_sha,
        "n_atlas": len(atlas_ids),
        "n_queries": len(query_ids),
        "n_gap_provisional": n_gap,
        "n_abstain": n_abstain,
        "n_postmask_shortfall": n_short,
        "topk": args.topk,
        "max_target_seqs": args.max_target_seqs,
        "per_query_sha256": file_sha256(args.per_query_output),
        "predictions_sha256": file_sha256(args.predictions_output),
        "workdir": str(args.workdir),
    }
    sidecar_path = args.per_query_output.with_suffix(".provenance.json")
    sidecar_path.write_text(json.dumps(sidecar, indent=2) + "\n")
    LOG.info(
        "wrote %s queries=%d gap≈%d abstain=%d shortfall=%d",
        args.per_query_output, len(query_ids), n_gap, n_abstain, n_short,
    )
    LOG.info("wrote %s", args.predictions_output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
