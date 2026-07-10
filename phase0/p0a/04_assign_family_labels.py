#!/usr/bin/env python3
"""Assign family-level labels from GFF Pfam IDs (tier-1 development labels).

Reads ``cds_metadata.tsv``, writes ``phase0/labels/family_labels.tsv``, and
patches ``primary_family_label`` / ``primary_family_source`` in metadata.

HMMER confirmatory labels: ``02_traditional_labels.py`` (separate file).
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.atomic_io import atomic_write_text  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402
from lib.schema_columns import format_row, header_line  # noqa: E402

LOG = logging.getLogger("family_labels")

FAMILY_LABEL_COLUMNS = (
    "cds_id",
    "primary_family_label",
    "primary_family_source",
    "primary_family_confidence",
    "label_pfam",
    "label_interpro",
    "label_tigrfam",
    "label_eggnog",
    "label_kegg",
    "label_cog",
    "label_pgap",
    "all_labels",
    "pfam_clan",
    "is_generic",
    "n_evidence_sources",
    "disagreement_flag",
)


def _parse_pfam_ids(raw: str) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.split("|") if x.strip()]


def _primary_pfam(pfam_ids: list[str]) -> str:
    """Longest accession lex tie-break (proxy for span when lengths unknown)."""
    if not pfam_ids:
        return ""
    return sorted(pfam_ids, key=lambda x: (-len(x), x))[0]


def assign_family_row(row: dict[str, str]) -> dict[str, str]:
    pfam_ids = _parse_pfam_ids(row.get("pfam_ids", ""))
    primary_pfam = _primary_pfam(pfam_ids)
    label_pfam = "|".join(f"{p}:{p}" for p in pfam_ids) if pfam_ids else ""
    primary = f"{primary_pfam}:{primary_pfam}" if primary_pfam else ""
    return {
        "cds_id": row["cds_id"],
        "primary_family_label": primary,
        "primary_family_source": "pfam" if primary else "",
        "primary_family_confidence": "high" if primary else "none",
        "label_pfam": label_pfam,
        "label_interpro": "",
        "label_tigrfam": "",
        "label_eggnog": "",
        "label_kegg": "",
        "label_cog": "",
        "label_pgap": "",
        "all_labels": label_pfam,
        "pfam_clan": "",
        "is_generic": "False" if primary else "True",
        "n_evidence_sources": str(1 if primary else 0),
        "disagreement_flag": "False",
    }


def write_family_labels(path: Path, records: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FAMILY_LABEL_COLUMNS, delimiter="\t")
        w.writeheader()
        for rec in records:
            w.writerow(rec)


def patch_metadata(rows: list[dict[str, str]], records: list[dict[str, str]]) -> None:
    by_id = {r["cds_id"]: r for r in records}
    for row in rows:
        rec = by_id.get(row["cds_id"])
        if not rec:
            continue
        row["primary_family_label"] = rec["primary_family_label"]
        row["primary_family_source"] = rec["primary_family_source"]


def write_coverage_report(
    path: Path,
    records: list[dict[str, str]],
    *,
    min_atlas: int,
) -> None:
    labeled = [r for r in records if r["primary_family_label"]]
    fam_counts = Counter(r["primary_family_label"] for r in labeled)
    n_fam = len(fam_counts)
    n_ge_min = sum(1 for _, c in fam_counts.items() if c >= min_atlas)
    lines = [
        "# Family label coverage (GFF Pfam tier-1)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        "| Metric | Value |",
        "|--------|------:|",
        f"| CDS rows | {len(records)} |",
        f"| Pfam-labeled | {len(labeled)} |",
        f"| frac_pfam_labeled | {len(labeled) / len(records):.4f} |" if records else "| frac_pfam_labeled | — |",
        f"| Distinct families | {n_fam} |",
        f"| Families with n>={min_atlas} | {n_ge_min} |",
        "",
        "## Top families by count",
        "",
        "| primary_family_label | n |",
        "|----------------------|--:|",
    ]
    for fam, n in fam_counts.most_common(25):
        lines.append(f"| `{fam}` | {n} |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path, default=Path("phase0/labels/family_labels.tsv"))
    p.add_argument("--coverage-md", type=Path,
                   default=Path("phase0/reports/family_label_coverage.md"))
    p.add_argument("--min-atlas", type=int, default=5)
    p.add_argument(
        "--no-patch-metadata",
        action="store_true",
        help="Write family_labels.tsv only; do not rewrite cds_metadata.tsv "
             "(avoids races when multiple jobs assign labels).",
    )
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.metadata.is_file():
        LOG.error("missing metadata: %s", args.metadata)
        return 1
    with open(args.metadata) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    records = [assign_family_row(r) for r in rows]
    write_family_labels(args.output, records)
    if not args.no_patch_metadata:
        patch_metadata(rows, records)
        body = header_line() + "\n" + "\n".join(
            "\t".join(format_row(row)) for row in rows
        ) + "\n"
        atomic_write_text(args.metadata, body)
    write_coverage_report(args.coverage_md, records, min_atlas=args.min_atlas)
    n_labeled = sum(1 for r in records if r["primary_family_label"])
    LOG.info("wrote %s (%d/%d Pfam-labeled)", args.output, n_labeled, len(records))
    LOG.info("coverage report → %s", args.coverage_md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
