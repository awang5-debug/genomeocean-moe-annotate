#!/usr/bin/env python3
"""Assign multi-domain composite labels (tier-1 GFF or tier-2 HMMER).

Preserves multi-function broad components instead of collapsing to ``mixed-ambiguous``.
Writes ``phase0/labels/multidomain_labels.tsv`` and patches ``domain_architecture``
in ``cds_metadata.tsv``.

Run after ``03_assign_broad_labels.py``. Prefer ``--tier hmmer`` when
``domain_architecture.tsv`` exists from ``02_traditional_labels.py``.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.atomic_io import atomic_write_text  # noqa: E402
from lib.multidomain_labels import (  # noqa: E402
    MULTIDOMAIN_LABEL_COLUMNS,
    architecture_row_from_gff_pfams,
    assign_multidomain_label,
    load_ruleset,
    parse_pfam_ids,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402
from lib.schema_columns import format_row, header_line  # noqa: E402

LOG = logging.getLogger("multidomain_labels")


def load_rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def load_architecture(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    return {r["cds_id"]: r for r in load_rows(path) if r.get("cds_id")}


def write_multidomain_labels(path: Path, records: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MULTIDOMAIN_LABEL_COLUMNS, delimiter="\t")
        w.writeheader()
        for rec in records:
            w.writerow(rec)


def write_metadata(path: Path, rows: list[dict[str, str]]) -> None:
    body = header_line() + "\n" + "\n".join(
        "\t".join(format_row(row)) for row in rows
    ) + "\n"
    atomic_write_text(path, body)


def write_coverage_report(
    path: Path,
    records: list[dict[str, str]],
    rows: list[dict[str, str]],
    *,
    tier: str,
    commit: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    by_split = Counter()
    eval_by_split = Counter()
    composites = Counter()
    arch_class = Counter()
    for rec, row in zip(records, rows):
        sp = row.get("split_random", "")
        if rec["is_multidomain"] == "True":
            by_split[sp] += 1
            arch_class[rec["architecture_class"]] += 1
        if rec["evaluation_eligible"] == "True":
            eval_by_split[sp] += 1
            if rec["composite_broad_label"]:
                composites[rec["composite_broad_label"]] += 1

    lines = [
        "# Multi-domain label coverage",
        "",
        f"- **Tier:** `{tier}`",
        f"- **Commit:** `{commit}`",
        f"- **UTC:** {utc_now()}",
        "",
        "## Counts",
        "",
        f"- Total CDS: **{len(records)}**",
        f"- Multi-domain (`is_multidomain`): **{sum(1 for r in records if r['is_multidomain'] == 'True')}**",
        f"- Eval-eligible (`multi_distinct` + ≥2 distinct Pfams): "
        f"**{sum(1 for r in records if r['evaluation_eligible'] == 'True')}**",
        "",
        "### By random split (multidomain)",
        "",
        "| split | n_multidomain | n_eval_eligible |",
        "|-------|---------------|-----------------|",
    ]
    for sp in ("atlas", "calibration", "query", "excluded"):
        lines.append(
            f"| {sp} | {by_split.get(sp, 0)} | {eval_by_split.get(sp, 0)} |",
        )
    lines.extend([
        "",
        "### Architecture class (multidomain only)",
        "",
    ])
    for k, v in arch_class.most_common():
        lines.append(f"- `{k}`: {v}")
    lines.extend([
        "",
        "### Top composite labels (eval-eligible)",
        "",
    ])
    for comp, n in composites.most_common(15):
        lines.append(f"- `{comp}`: {n}")
    if not composites:
        lines.append("- _(none)_")
    lines.extend([
        "",
        "## Eval design notes",
        "",
        "- **Primary multidomain endpoint:** Pfam component recall@10 on "
        "`multi_distinct` queries with ≥2 distinct Pfam accessions "
        "(HMMER tier-2). Broad YAML is too sparse for ≥2 broad components.",
        "- **GFF tier-1:** development only; architecture coordinates absent → "
        "`architecture_class=unresolved` → not eval-eligible.",
        "- Atlas must include HMMER architecture for same-label neighbor retrieval.",
        "",
    ])
    path.write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--rules", type=Path, default=Path("phase0/data/broad_label_rules.yaml"))
    p.add_argument(
        "--architecture", type=Path,
        default=Path("phase0/labels/domain_architecture.tsv"),
    )
    p.add_argument(
        "--tier", choices=("gff", "hmmer"), default="gff",
        help="gff: pfam_ids from metadata; hmmer: domain_architecture.tsv",
    )
    p.add_argument("--output", type=Path, default=Path("phase0/labels/multidomain_labels.tsv"))
    p.add_argument(
        "--coverage-report", type=Path,
        default=Path("phase0/reports/multidomain_label_coverage.md"),
    )
    p.add_argument("--no-update-metadata", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.metadata.is_file():
        LOG.error("missing metadata: %s", args.metadata)
        return 1

    ruleset = load_ruleset(args.rules)
    rows = load_rows(args.metadata)
    arch_map = load_architecture(args.architecture)

    if args.tier == "hmmer" and not arch_map:
        LOG.error("tier=hmmer requires %s — run 02_traditional_labels.py first", args.architecture)
        return 1

    records: list[dict[str, str]] = []
    for row in rows:
        cid = row["cds_id"]
        eligible = row.get("eligible") == "True"
        if args.tier == "hmmer":
            arch = arch_map.get(cid)
            if not arch:
                pfams: list[str] = []
                arch_class = "single"
                is_md = False
                n_dom = 0
            else:
                pfams = parse_pfam_ids(arch.get("architecture_pfam_acc", ""))
                arch_class = arch.get("architecture_class", "single")
                is_md = arch.get("is_multidomain") == "True"
                n_dom = int(arch.get("n_domains", "0") or 0)
            label_source = "hmmer"
        else:
            pfams = parse_pfam_ids(row.get("pfam_ids", ""))
            arch_gff = architecture_row_from_gff_pfams(cid, pfams)
            arch_class = arch_gff["architecture_class"]
            is_md = arch_gff["is_multidomain"] == "True"
            n_dom = int(arch_gff["n_domains"])
            label_source = "gff"

        rec = assign_multidomain_label(
            cid,
            pfams,
            architecture_class=arch_class,
            is_multidomain=is_md,
            n_domains=n_dom,
            label_source=label_source,
            ruleset=ruleset,
            metadata_eligible=eligible,
        )
        records.append(rec)
        if not args.no_update_metadata:
            row["domain_architecture"] = rec["architecture_pfam_acc"]

    write_multidomain_labels(args.output, records)
    commit = git_head_sha(_HERE.parents[1]) or ""
    write_coverage_report(args.coverage_report, records, rows, tier=args.tier, commit=commit)

    prov = args.output.with_suffix(".provenance.json")
    prov.write_text(json.dumps({
        "tier": args.tier,
        "code_commit": commit,
        "evaluation_utc": utc_now(),
        "n_rows": len(records),
        "n_multidomain": sum(1 for r in records if r["is_multidomain"] == "True"),
        "n_eval_eligible": sum(1 for r in records if r["evaluation_eligible"] == "True"),
    }, indent=2) + "\n")

    if not args.no_update_metadata:
        write_metadata(args.metadata, rows)

    LOG.info(
        "wrote %s tier=%s multidomain=%d eval_eligible=%d",
        args.output,
        args.tier,
        sum(1 for r in records if r["is_multidomain"] == "True"),
        sum(1 for r in records if r["evaluation_eligible"] == "True"),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
