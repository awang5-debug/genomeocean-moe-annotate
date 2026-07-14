#!/usr/bin/env python3
"""Build Regime C hypothetical-but-evidenced query slice.

Queries with broad_label = hypothetical-uncharacterized (locked) and a
non-empty HMMER primary_family_label with ≥ min atlas support under the
leave_genus family atlas filter.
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
sys.path.insert(0, str(_HERE))

from lib.provenance import git_head_sha, utc_now  # noqa: E402
import importlib.util

_spec = importlib.util.spec_from_file_location("ret08", _HERE / "08_retrieval.py")
assert _spec and _spec.loader
_ret = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_ret)

LOG = logging.getLogger("hypo_evidenced_slice")

DEFAULT_BROAD = "hypothetical-uncharacterized"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--family-labels", type=Path,
                   default=Path("phase0/labels/family_labels_hmmer.tsv"))
    p.add_argument("--atlas-members", type=Path,
                   default=Path("phase0/atlas/atlas_A1_leave_genus_members.tsv"))
    p.add_argument("--split-policy", default="leave_genus")
    p.add_argument("--query-split", default="query")
    p.add_argument("--broad-label", default=DEFAULT_BROAD)
    p.add_argument("--include-mixed-ambiguous", action="store_true",
                   help="Exploratory only — do not use for confirmatory win.")
    p.add_argument("--min-family-atlas", type=int, default=5)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/hypothetical_evidenced_query_slice.tsv"))
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    rows = _ret.load_rows(args.metadata)
    family_map = _ret.load_family_label_map(args.family_labels)
    cds_to_row = {r["cds_id"]: i for i, r in enumerate(rows)}
    split_col = _ret.SPLIT_COLUMNS[args.split_policy]

    allowed_broad = {args.broad_label}
    if args.include_mixed_ambiguous:
        allowed_broad.add("mixed-ambiguous")

    member_ids = _ret.load_member_ids(args.atlas_members)
    atlas_idx = [cds_to_row[cid] for cid in member_ids if cid in cds_to_row]
    atlas_idx = [
        i for i in atlas_idx if _ret.label_for_row(rows[i], "family", family_map)
    ]
    atlas_idx = _ret.filter_atlas_by_label_count(
        atlas_idx, rows, "family", family_map, args.min_family_atlas,
    )
    atlas_fams = {
        _ret.label_for_row(rows[i], "family", family_map) for i in atlas_idx
    }

    n_in = 0
    out_rows: list[dict[str, str]] = []
    for r in rows:
        if r.get("eligible") != "True":
            continue
        if r.get(split_col) != args.query_split:
            continue
        n_in += 1
        if r.get("broad_label", "") not in allowed_broad:
            continue
        fam = _ret.label_for_row(r, "family", family_map)
        if not fam or fam not in atlas_fams:
            continue
        out_rows.append({
            "cds_id": r["cds_id"],
            "broad_label": r.get("broad_label", ""),
            "primary_family_label": fam,
            "split_policy": args.split_policy,
            "query_split": args.query_split,
        })

    LOG.info("N_in query-split eligible=%d  N_out slice=%d", n_in, len(out_rows))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "cds_id", "broad_label", "primary_family_label",
        "split_policy", "query_split",
    ]
    with open(args.output, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(out_rows)

    args.output.with_suffix(".provenance.json").write_text(json.dumps({
        "generated": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
        "broad_labels": sorted(allowed_broad),
        "n_in": n_in,
        "n_out": len(out_rows),
        "confirmatory": not args.include_mixed_ambiguous,
    }, indent=2) + "\n")
    print(f"wrote {args.output} n={len(out_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
