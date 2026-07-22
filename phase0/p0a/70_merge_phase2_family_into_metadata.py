#!/usr/bin/env python3
"""Merge Phase2 HMMER family + domain architecture into cds_metadata.tsv.

Writes/overwrites ``primary_family_label``, ``pfam_ids``, and related columns
needed for family retrieval and Q2 multidomain. Does not drop other columns.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("merge_phase2_family")


def _index(path: Path, key: str = "cds_id") -> dict[str, dict]:
    with open(path) as f:
        return {(r.get(key) or "").strip(): r for r in csv.DictReader(f, delimiter="\t") if r.get(key)}


def merge_rows(
    meta_rows: list[dict[str, str]],
    family: dict[str, dict],
    arch: dict[str, dict],
) -> list[dict[str, str]]:
    out = []
    for r in meta_rows:
        row = dict(r)
        cid = (row.get("cds_id") or "").strip()
        fam = family.get(cid) or {}
        ar = arch.get(cid) or {}
        if fam.get("primary_family_label"):
            row["primary_family_label"] = fam["primary_family_label"]
            row["primary_family_source"] = fam.get("primary_family_source", "hmmer_pfam")
        if fam.get("label_pfam"):
            row["pfam_ids"] = fam["label_pfam"].replace("|", ";")
        if ar.get("domain_architecture"):
            row["domain_architecture"] = ar["domain_architecture"]
        if ar.get("is_multidomain"):
            row["is_multidomain"] = ar["is_multidomain"]
        if ar.get("n_domains"):
            row["n_domains"] = ar["n_domains"]
        out.append(row)
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, required=True)
    p.add_argument("--family-labels", type=Path, required=True)
    p.add_argument("--domain-architecture", type=Path, default=None)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--min-eligible-fill-rate",
        type=float,
        default=0.0,
        help="If >0, require this fraction of eligible rows to have primary_family_label",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.metadata, args.family_labels):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    with open(args.metadata) as f:
        meta_rows = list(csv.DictReader(f, delimiter="\t"))
        fields = list(meta_rows[0].keys()) if meta_rows else []
    family = _index(args.family_labels)
    arch: dict[str, dict] = {}
    if args.domain_architecture and args.domain_architecture.is_file():
        arch = _index(args.domain_architecture)

    pre_sha = file_sha256(args.metadata)
    merged = merge_rows(meta_rows, family, arch)
    for extra in (
        "primary_family_label", "primary_family_source", "pfam_ids",
        "domain_architecture", "is_multidomain", "n_domains",
    ):
        if extra not in fields:
            fields.append(extra)

    n_fam = sum(1 for r in merged if (r.get("primary_family_label") or "").strip())
    n_pfam = sum(1 for r in merged if (r.get("pfam_ids") or "").strip())
    n_md = sum(1 for r in merged if str(r.get("is_multidomain", "")).lower() in {"1", "true"})
    n_eligible = sum(
        1 for r in merged if str(r.get("eligible", "")).lower() in {"1", "true"}
    )
    n_elig_fam = sum(
        1 for r in merged
        if str(r.get("eligible", "")).lower() in {"1", "true"}
        and (r.get("primary_family_label") or "").strip()
    )
    fill_rate = (n_elig_fam / n_eligible) if n_eligible else 0.0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        w.writerows(merged)

    side = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "n_rows": len(merged),
        "n_with_primary_family_label": n_fam,
        "n_with_pfam_ids": n_pfam,
        "n_multidomain": n_md,
        "n_eligible": n_eligible,
        "n_eligible_with_family": n_elig_fam,
        "eligible_family_fill_rate": fill_rate,
        "metadata_pre_merge_sha256": pre_sha,
        "family_labels_sha256": file_sha256(args.family_labels),
        "output_sha256": file_sha256(args.output),
    }
    status = "ok"
    if args.min_eligible_fill_rate > 0 and fill_rate < args.min_eligible_fill_rate:
        status = "incomplete_family_fill"
        side["min_eligible_fill_rate"] = args.min_eligible_fill_rate
    side["status"] = status
    args.output.with_suffix(args.output.suffix + ".family_merge.provenance.json").write_text(
        json.dumps(side, indent=2, sort_keys=True) + "\n"
    )
    LOG.info(
        "wrote %s n_family=%d n_pfam_ids=%d n_multidomain=%d fill_rate=%.3f status=%s",
        args.output, n_fam, n_pfam, n_md, fill_rate, status,
    )
    if status != "ok":
        LOG.error(
            "eligible family fill_rate %.3f < min %.3f",
            fill_rate, args.min_eligible_fill_rate,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
