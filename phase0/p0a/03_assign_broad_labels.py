#!/usr/bin/env python3
"""Assign broad-function labels from ``broad_label_rules.yaml``.

Reads ``cds_metadata.tsv``, writes ``phase0/labels/broad_labels.tsv``, and
updates ``broad_label`` / ``label_confidence`` columns in the metadata file.

Family labels (HMMER / eggNOG) are out of scope here; see Phase 0 plan §9.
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

from lib.broad_rules import assign_broad_label, load_rules  # noqa: E402
from lib.provenance import git_head_sha, utc_now  # noqa: E402
from lib.schema_columns import CDS_METADATA_COLUMNS, format_row, header_line  # noqa: E402

LOG = logging.getLogger("broad_labels")

BROAD_LABEL_COLUMNS = (
    "cds_id",
    "broad_label",
    "broad_label_rule_id",
    "broad_label_confidence",
    "contributing_evidence",
    "alternate_categories",
    "evaluation_eligible",
)


def load_metadata(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows:
        return rows
    missing = [c for c in CDS_METADATA_COLUMNS if c not in rows[0]]
    if missing:
        LOG.warning("metadata missing columns (will pad): %s", missing)
    return rows


def write_metadata(path: Path, rows: list[dict[str, str]]) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", newline="") as f:
        f.write(header_line() + "\n")
        for row in rows:
            f.write("\t".join(format_row(row)) + "\n")
    tmp.replace(path)


def write_broad_labels(path: Path, results: list[tuple[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(BROAD_LABEL_COLUMNS)
        for cds_id, res in results:
            w.writerow([
                cds_id,
                res.broad_label,
                res.broad_label_rule_id,
                res.broad_label_confidence,
                res.contributing_evidence,
                res.alternate_categories,
                "True" if res.evaluation_eligible else "False",
            ])


def write_provenance(
    path: Path,
    ruleset,
    counts: Counter[str],
    zero_rules: list[str],
    n_rows: int,
    commit: str,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "rules_yaml_sha256": ruleset.rules_yaml_sha256,
        "schema_version": ruleset.schema_version,
        "code_commit": commit,
        "evaluation_utc": utc_now(),
        "n_cds": n_rows,
        "counts_by_category": dict(sorted(counts.items())),
        "rules_zero_hits": zero_rules,
        "n_evaluation_eligible": sum(
            counts.get(c, 0)
            for c in counts
            if c not in ("mixed-ambiguous", "hypothetical-uncharacterized")
        ),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--rules", type=Path, default=Path("phase0/data/broad_label_rules.yaml"))
    p.add_argument("--output-labels", type=Path,
                   default=Path("phase0/labels/broad_labels.tsv"))
    p.add_argument("--provenance", type=Path,
                   default=Path("phase0/labels/broad_label_rules.provenance.json"))
    p.add_argument("--no-update-metadata", action="store_true",
                   help="Only write broad_labels.tsv; do not patch metadata.")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if not args.metadata.is_file():
        LOG.error("missing metadata: %s", args.metadata)
        return 1

    ruleset = load_rules(args.rules)
    rows = load_metadata(args.metadata)
    if not rows:
        LOG.error("empty metadata")
        return 1

    rule_hits: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    label_results: list[tuple[str, object]] = []

    for row in rows:
        res = assign_broad_label(row, ruleset)
        label_results.append((row["cds_id"], res))
        category_counts[res.broad_label] += 1
        if res.broad_label_rule_id:
            for rid in res.broad_label_rule_id.split("|"):
                if rid:
                    rule_hits[rid] += 1
        if not args.no_update_metadata:
            row["broad_label"] = res.broad_label
            row["label_confidence"] = res.broad_label_confidence

    write_broad_labels(args.output_labels, label_results)
    LOG.info("wrote %s (%d rows)", args.output_labels, len(label_results))

    if not args.no_update_metadata:
        write_metadata(args.metadata, rows)
        LOG.info("updated %s", args.metadata)

    zero_rules = sorted(
        r["id"] for r in ruleset.rules if rule_hits.get(r["id"], 0) == 0
    )
    commit = git_head_sha(_HERE.parents[1]) or ""
    write_provenance(
        args.provenance, ruleset, category_counts, zero_rules, len(rows), commit,
    )
    LOG.info("wrote %s", args.provenance)

    eligible = sum(1 for _, r in label_results if r.evaluation_eligible)
    LOG.info(
        "categories: %d eligible / %d total; top: %s",
        eligible,
        len(rows),
        ", ".join(f"{k}={v}" for k, v in category_counts.most_common(5)),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
