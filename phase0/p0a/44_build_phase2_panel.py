#!/usr/bin/env python3
"""Assign Phase 2 75/75 development/confirmation roles from a candidate genome TSV.

Selection uses only taxonomy, assembly quality, genome size, and annotation
availability — never BC3, DIAMOND, MoE, protein-LM, or Pfam-support. After
assignment, report family-support attrition if a CDS metadata table is provided.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.phase2_annotator_config import (  # noqa: E402
    N_CONFIRMATION_GENOMES,
    N_DEVELOPMENT_GENOMES,
    N_PANEL_GENOMES,
    PANEL_SEED,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_panel")


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def assign_roles(
    candidates: list[dict[str, str]],
    *,
    n_dev: int,
    n_conf: int,
    seed: int,
) -> tuple[list[dict[str, str]], dict]:
    """Genus-disjoint 75/75 assignment with taxonomic-group balancing when possible."""
    by_genus: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in candidates:
        genus = row.get("genus") or row.get("genome_id", "")
        by_genus[genus].append(row)
    # One genome per genus preferred for leave-genus honesty
    picks: list[dict[str, str]] = []
    for genus, rows in sorted(by_genus.items()):
        rows_sorted = sorted(rows, key=lambda r: r.get("genome_id", ""))
        picks.append(rows_sorted[0])
    if len(picks) < n_dev + n_conf:
        raise ValueError(
            f"need ≥{n_dev + n_conf} genera after one-per-genus, got {len(picks)}"
        )
    rng = random.Random(seed)
    # Stratify by taxonomic_group when present
    by_group: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in picks:
        by_group[row.get("taxonomic_group") or "ungrouped"].append(row)
    selected: list[dict[str, str]] = []
    # Round-robin across groups for diversity
    groups = sorted(by_group.keys())
    pointers = {g: 0 for g in groups}
    for g in groups:
        rng.shuffle(by_group[g])
    while len(selected) < n_dev + n_conf:
        progressed = False
        for g in groups:
            i = pointers[g]
            if i < len(by_group[g]):
                selected.append(by_group[g][i])
                pointers[g] = i + 1
                progressed = True
                if len(selected) >= n_dev + n_conf:
                    break
        if not progressed:
            break
    if len(selected) < n_dev + n_conf:
        raise ValueError(f"could only select {len(selected)} genomes")
    rng.shuffle(selected)
    # Assign half to each role with genus check (already one-per-genus)
    out = []
    for i, row in enumerate(selected[: n_dev + n_conf]):
        role = "development" if i < n_dev else "confirmation"
        rec = dict(row)
        rec["phase2_role"] = role
        out.append(rec)
    dev_genera = {r.get("genus") for r in out if r["phase2_role"] == "development"}
    conf_genera = {r.get("genus") for r in out if r["phase2_role"] == "confirmation"}
    overlap = dev_genera & conf_genera
    if overlap:
        raise ValueError(f"genus overlap between roles: {sorted(overlap)[:5]}")
    stats = {
        "n_candidates": len(candidates),
        "n_genera_available": len(by_genus),
        "n_selected": len(out),
        "n_development": sum(1 for r in out if r["phase2_role"] == "development"),
        "n_confirmation": sum(1 for r in out if r["phase2_role"] == "confirmation"),
        "taxonomic_group_counts": dict(Counter(
            r.get("taxonomic_group") or "ungrouped" for r in out
        )),
        "selection_policy": (
            "one_genome_per_genus; taxonomic_group round-robin; "
            "seeded shuffle; never Pfam-support / method performance"
        ),
        "design_note": (
            "one_genome_per_genus means development leave-genus CV cannot "
            "separate leave-genome vs leave-genus; confirmation uses all "
            "development genomes as atlas and sealed queries with no "
            "within-confirmation leave-genus."
        ),
    }
    return out, stats


def family_support_attrition(
    panel: list[dict[str, str]],
    metadata: list[dict[str, str]],
    family_labels: list[dict[str, str]],
    *,
    min_family_atlas: int = 5,
) -> dict:
    """Report post-selection family-support attrition; do not reselect."""
    genome_ids = {r["genome_id"] for r in panel}
    fam = {
        r["cds_id"]: r.get("primary_family_label", "")
        for r in family_labels if r.get("cds_id")
    }
    cds = [
        r for r in metadata
        if r.get("genome_id") in genome_ids and r.get("eligible") == "True"
    ]
    # Approximate atlas = development genomes only
    dev = {r["genome_id"] for r in panel if r["phase2_role"] == "development"}
    atlas_counts: Counter[str] = Counter()
    for r in cds:
        if r.get("genome_id") not in dev:
            continue
        label = fam.get(r.get("cds_id", ""), "")
        if label:
            atlas_counts[label] += 1
    supported = {lab for lab, n in atlas_counts.items() if n >= min_family_atlas}
    query_cds = [r for r in cds if r.get("genome_id") not in dev]
    n_query_labeled = sum(1 for r in query_cds if fam.get(r.get("cds_id", "")))
    n_query_supported = sum(
        1 for r in query_cds
        if fam.get(r.get("cds_id", "")) in supported
    )
    return {
        "min_family_atlas": min_family_atlas,
        "n_atlas_families": len(atlas_counts),
        "n_supported_families": len(supported),
        "n_query_cds": len(query_cds),
        "n_query_with_family_label": n_query_labeled,
        "n_query_with_supported_family": n_query_supported,
        "attrition_unsupported_labeled_queries": n_query_labeled - n_query_supported,
        "note": "Reported after selection; genomes were not reselected to enrich support.",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--candidates", type=Path, required=True,
                   help="TSV with genome_id, genus, taxonomic_group, assembly fields")
    p.add_argument("--n-development", type=int, default=N_DEVELOPMENT_GENOMES)
    p.add_argument("--n-confirmation", type=int, default=N_CONFIRMATION_GENOMES)
    p.add_argument("--seed", type=int, default=PANEL_SEED)
    p.add_argument("--metadata", type=Path, default=None)
    p.add_argument("--family-labels", type=Path, default=None)
    p.add_argument("--output", type=Path,
                   default=Path("phase0/data/phase2_panel_genomes.tsv"))
    p.add_argument("--sidecar", type=Path, default=None)
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.n_development + args.n_confirmation != N_PANEL_GENOMES and (
        args.n_development != N_DEVELOPMENT_GENOMES
    ):
        LOG.warning(
            "non-default panel size %d+%d (locked default %d)",
            args.n_development, args.n_confirmation, N_PANEL_GENOMES,
        )
    candidates = _rows(args.candidates)
    required = {"genome_id", "genus"}
    if not candidates or not required.issubset(candidates[0]):
        LOG.error("candidates TSV must include genome_id and genus")
        return 1
    try:
        panel, stats = assign_roles(
            candidates,
            n_dev=args.n_development,
            n_conf=args.n_confirmation,
            seed=args.seed,
        )
    except ValueError as exc:
        LOG.error("%s", exc)
        return 1

    attrition = None
    if args.metadata and args.metadata.is_file() and args.family_labels and (
        args.family_labels.is_file()
    ):
        attrition = family_support_attrition(
            panel, _rows(args.metadata), _rows(args.family_labels),
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    fields = list(panel[0].keys())
    with open(args.output, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(panel)

    sidecar_path = args.sidecar or args.output.with_suffix(".provenance.json")

    def _role_counts(role: str) -> dict:
        sub = [r for r in panel if r["phase2_role"] == role]
        return {
            "n": len(sub),
            "taxonomic_group": dict(Counter(
                r.get("taxonomic_group") or "ungrouped" for r in sub
            )),
            "gc_bin": dict(Counter(r.get("gc_bin") or "unknown" for r in sub)),
        }

    payload = {
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "candidates_sha256": file_sha256(args.candidates),
        "seed": args.seed,
        "stats": stats,
        "role_wise": {
            "development": _role_counts("development"),
            "confirmation": _role_counts("confirmation"),
        },
        "family_support_attrition": attrition,
        "panel_sha256": file_sha256(args.output),
        "notes": (
            "Role assignment is seed-random after taxonomic round-robin; "
            "role-wise GC/taxonomy may be uneven. Do not reshuffle post-hoc."
        ),
    }
    sidecar_path.write_text(json.dumps(payload, indent=2) + "\n")
    LOG.info(
        "wrote %s (%d development / %d confirmation)",
        args.output, stats["n_development"], stats["n_confirmation"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
