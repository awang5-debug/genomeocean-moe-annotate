#!/usr/bin/env python3
"""HMMER Pfam scanning for tier-2 labels and domain architecture.

Runs ``hmmscan`` on eligible CDS proteins when HMMER + Pfam-A are available.

Outputs:
  - ``phase0/labels/family_labels_hmmer.tsv`` (query holdout by default)
  - ``phase0/labels/domain_architecture.tsv`` (atlas+query eligible by default)

Atlas must have architecture labels for multi-domain retrieval eval.

Usage (LRC):
  bash submit/p0a/run_traditional_labels.sh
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

from lib.multidomain_labels import (  # noqa: E402
    DOMAIN_ARCHITECTURE_COLUMNS,
    architecture_row_from_domains,
    parse_domtblout,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("traditional_labels")

SCOPE_SPLITS = {
    "query": lambda r: r.get("split_random") == "query",
    "eligible": lambda r: r.get("eligible") == "True",
    "all": lambda r: True,
}


def load_metadata_rows(metadata: Path, scope: str) -> list[dict[str, str]]:
    with open(metadata) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    pred = SCOPE_SPLITS[scope]
    return [r for r in rows if pred(r)]


def write_fasta(target_rows: list[dict[str, str]], protein_faa: Path, out_faa: Path) -> int:
    want = {r["cds_id"] for r in target_rows}
    n = 0
    out_faa.parent.mkdir(parents=True, exist_ok=True)
    with open(protein_faa) as fin, open(out_faa, "w") as fout:
        keep = False
        for line in fin:
            if line.startswith(">"):
                hdr = line[1:].strip().split()[0]
                keep = hdr in want or any(hdr.startswith(w) for w in want)
                if keep:
                    n += 1
            if keep:
                fout.write(line)
    return n


def run_hmmscan(
    query_faa: Path,
    pfam_hmm: Path,
    domtblout: Path,
    *,
    cpus: int,
) -> None:
    hmmscan = shutil.which("hmmscan")
    if not hmmscan:
        raise FileNotFoundError("hmmscan not in PATH — see phase0/data/tools_audit.md")
    if not pfam_hmm.is_file():
        raise FileNotFoundError(f"Pfam database missing: {pfam_hmm}")
    domtblout.parent.mkdir(parents=True, exist_ok=True)
    # --noali: skip per-domain alignments in stdout (huge I/O; we only need domtblout).
    # --notextw: avoid wrapping; keeps logs small if any text leaks through.
    cmd = [
        hmmscan,
        "--domtblout", str(domtblout),
        "--cpu", str(cpus),
        "--noali",
        "--notextw",
        "-E", "1e-5",
        str(pfam_hmm),
        str(query_faa),
    ]
    LOG.info("running: %s", " ".join(cmd))
    # Alignments go to --domtblout only; suppress text stdout (was multi-GB / walltime killer).
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def lookup_hits(cds_id: str, hits: dict[str, list]) -> list:
    if cds_id in hits:
        return hits[cds_id]
    short = cds_id.split("|")[0]
    return hits.get(short, [])


def write_hmmer_family_labels(
    out_path: Path,
    rows: list[dict[str, str]],
    hits: dict[str, list],
) -> None:
    cols = (
        "cds_id", "primary_family_label", "primary_family_source",
        "primary_family_confidence", "label_pfam", "pfam_clan",
        "is_generic", "n_evidence_sources", "disagreement_flag",
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t")
        w.writeheader()
        for row in rows:
            cid = row["cds_id"]
            doms = lookup_hits(cid, hits)
            pfams = [d.pfam for d in doms]
            primary = f"{pfams[0]}:{pfams[0]}" if pfams else ""
            w.writerow({
                "cds_id": cid,
                "primary_family_label": primary,
                "primary_family_source": "hmmer_pfam" if primary else "",
                "primary_family_confidence": "high" if primary else "none",
                "label_pfam": "|".join(pfams),
                "pfam_clan": "",
                "is_generic": "False" if primary else "True",
                "n_evidence_sources": str(len(pfams)),
                "disagreement_flag": "False",
            })


def write_domain_architecture(
    out_path: Path,
    rows: list[dict[str, str]],
    hits: dict[str, list],
) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    n_md = 0
    with open(out_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=DOMAIN_ARCHITECTURE_COLUMNS, delimiter="\t")
        w.writeheader()
        for row in rows:
            cid = row["cds_id"]
            doms = lookup_hits(cid, hits)
            if doms:
                rec = architecture_row_from_domains(cid, doms)
            else:
                rec = architecture_row_from_domains(cid, [])
            w.writerow(rec)
            if rec["is_multidomain"] == "True":
                n_md += 1
    return n_md


def write_empty_outputs(
    family_out: Path,
    arch_out: Path,
    rows: list[dict[str, str]],
    query_rows: list[dict[str, str]],
) -> None:
    write_hmmer_family_labels(family_out, query_rows, {})
    write_domain_architecture(arch_out, rows, {})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--protein-faa", type=Path, default=Path("phase0/cds/protein_sequences.faa"))
    p.add_argument("--pfam-hmm", type=Path, default=Path("phase0/data/pfam/Pfam-A.hmm"))
    p.add_argument("--scratch-dir", type=Path, default=Path("phase0/.scratch/hmmer"))
    p.add_argument("--output", type=Path, default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument(
        "--architecture-output", type=Path,
        default=Path("phase0/labels/domain_architecture.tsv"),
    )
    p.add_argument(
        "--architecture-scope", choices=sorted(SCOPE_SPLITS), default="eligible",
        help="CDS scope for domain_architecture.tsv (default: all eligible = atlas+query).",
    )
    p.add_argument(
        "--family-scope", choices=sorted(SCOPE_SPLITS), default="eligible",
        help="CDS scope for family_labels_hmmer.tsv "
             "(default: eligible = atlas+query; needed for family retrieval).",
    )
    p.add_argument("--cpus", type=int, default=4)
    p.add_argument(
        "--reuse-domtblout", type=Path, default=None,
        help="Skip hmmscan; parse an existing domtblout (rewrite labels only).",
    )
    p.add_argument("--dry-run", action="store_true",
                   help="Write empty templates if HMMER unavailable.")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    arch_rows = load_metadata_rows(args.metadata, args.architecture_scope)
    family_rows = load_metadata_rows(args.metadata, args.family_scope)
    if not arch_rows:
        LOG.error("no CDS for architecture scope %r", args.architecture_scope)
        return 1
    if not family_rows:
        LOG.error("no CDS for family scope %r", args.family_scope)
        return 1

    scan_ids = {r["cds_id"] for r in arch_rows} | {r["cds_id"] for r in family_rows}
    scan_rows = load_metadata_rows(args.metadata, "all")
    scan_rows = [r for r in scan_rows if r["cds_id"] in scan_ids]

    if args.reuse_domtblout is not None:
        if not args.reuse_domtblout.is_file():
            LOG.error("missing --reuse-domtblout: %s", args.reuse_domtblout)
            return 1
        LOG.info("reusing domtblout %s (no hmmscan)", args.reuse_domtblout)
        hits = parse_domtblout(args.reuse_domtblout)
    elif args.dry_run or not shutil.which("hmmscan"):
        LOG.warning("HMMER unavailable — writing empty templates")
        write_empty_outputs(args.output, args.architecture_output, arch_rows, family_rows)
        return 0
    else:
        args.scratch_dir.mkdir(parents=True, exist_ok=True)
        scan_faa = args.scratch_dir / "hmmer_proteins.faa"
        domtbl = args.scratch_dir / "pfam.domtblout"
        n_seq = write_fasta(scan_rows, args.protein_faa, scan_faa)
        if n_seq == 0:
            LOG.error("no proteins written from %s", args.protein_faa)
            return 1
        run_hmmscan(scan_faa, args.pfam_hmm, domtbl, cpus=args.cpus)
        hits = parse_domtblout(domtbl)

    write_hmmer_family_labels(args.output, family_rows, hits)
    n_md = write_domain_architecture(args.architecture_output, arch_rows, hits)

    prov = args.architecture_output.with_suffix(".provenance.json")
    prov.write_text(json.dumps({
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "evaluation_utc": utc_now(),
        "architecture_scope": args.architecture_scope,
        "family_scope": args.family_scope,
        "n_architecture_rows": len(arch_rows),
        "n_multidomain": n_md,
        "n_with_hmmer_hits": sum(1 for r in arch_rows if lookup_hits(r["cds_id"], hits)),
    }, indent=2) + "\n")

    LOG.info(
        "wrote %s (%d rows) and %s (%d multidomain) commit=%s",
        args.output, len(family_rows),
        args.architecture_output, n_md,
        git_head_sha(_HERE.parents[1]) or "",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
