#!/usr/bin/env python3
"""MoE win/harm audit on locked Phase 1C G1 per-query results (exploratory).

Exploratory Phase 1C closeout. Does not reverse G1 Fail.
Does not authorize routing as a product annotator.
Any niche claim requires Phase 2 confirmation on sealed genomes.

May authorize preregistering a DIAMOND→MoE→BC3 confirmation arm; cannot lock
that as the product stack.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.phase2_annotator_config import (  # noqa: E402
    CANDIDATE_MOE_GAP_VIEWS,
    CONTROL_VIEW,
    MIN_GENOMES_WITH_MULTI_METRIC_MOE,
    MIN_MULTI_METRIC_MOE_WINS,
    is_multi_metric_moe_win,
    lock_moe_gap_view,
)
from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("moe_win_harm_audit")

BANNER = (
    "Exploratory Phase 1C closeout. Does not reverse G1 Fail.\n"
    "Does not authorize routing as a product annotator.\n"
    "Any niche claim requires Phase 2 confirmation on sealed genomes."
)


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _f(row: dict[str, str], key: str, default: float = float("nan")) -> float:
    raw = row.get(key, "")
    if raw == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _view(row: dict[str, str]) -> str:
    return row.get("feature_view") or row.get("baseline_name", "")


def index_per_query(
    rows: list[dict[str, str]],
    *,
    views: set[str],
    identity: str,
    label_field: str,
    split_policy: str = "leave_genus",
) -> dict[str, dict[str, dict[str, str]]]:
    """view -> query_cds_id -> row (scored only)."""
    out: dict[str, dict[str, dict[str, str]]] = {v: {} for v in views}
    for row in rows:
        view = _view(row)
        if view not in out:
            continue
        if row.get("identity_setting") != identity:
            continue
        if row.get("label_field", label_field) != label_field and row.get("label_field"):
            # broad/family files may omit label_field; accept if matches arg
            if row.get("label_field") not in ("", label_field):
                continue
        if row.get("split_policy", split_policy) not in ("", split_policy):
            continue
        if row.get("scored", "1") != "1":
            continue
        qid = row.get("query_cds_id", "")
        if qid:
            out[view][qid] = row
    return out


def validate_provenance(
    rows: list[dict[str, str]],
    *,
    expected_commit: str | None,
    expected_panel: str | None,
) -> None:
    if not rows:
        raise ValueError("empty per-query file")
    scored = [r for r in rows if r.get("scored", "1") == "1"]
    check = scored or rows
    if expected_commit:
        commits = {r.get("code_commit", "") for r in check}
        if "" in commits or None in commits:
            raise ValueError(
                "per-query rows missing code_commit while G1 JSON expects "
                f"{expected_commit}"
            )
        if expected_commit not in commits or len(commits) > 1:
            raise ValueError(
                f"per-query code_commit mismatch: expected {expected_commit}, "
                f"got {commits}"
            )
    if expected_panel:
        panels = {r.get("panel_fingerprint_sha256", "") for r in check}
        if "" in panels or None in panels:
            raise ValueError(
                "per-query rows missing panel_fingerprint_sha256 while G1 JSON "
                f"expects {expected_panel}"
            )
        if expected_panel not in panels or len(panels) > 1:
            raise ValueError(
                f"per-query panel fingerprint mismatch: expected {expected_panel}, "
                f"got {panels}"
            )


def paired_contingency(
    moe_map: dict[str, dict[str, str]],
    bc3_map: dict[str, dict[str, str]],
    metadata_by_id: dict[str, dict[str, str]],
) -> dict:
    qids = sorted(set(moe_map) & set(bc3_map))
    if not qids:
        return {
            "status": "incomplete",
            "n": 0,
            "moe_only": 0, "bc3_only": 0, "both": 0, "neither": 0,
            "multi_metric_moe_wins": 0,
            "per_genome": {},
            "joined": [],
        }
    cells = Counter()
    multi = 0
    per_genome: dict[str, Counter] = defaultdict(Counter)
    joined: list[dict] = []
    for qid in qids:
        m, b = moe_map[qid], bc3_map[qid]
        mh, bh = _f(m, "hit_at_10"), _f(b, "hit_at_10")
        mp, bp = _f(m, "precision_at_10"), _f(b, "precision_at_10")
        mmrr, bmrr = _f(m, "rr_first_hit"), _f(b, "rr_first_hit")
        mnd = _f(m, "ndcg_at_10")
        bnd = _f(b, "ndcg_at_10")
        d_prec = mp - bp if math.isfinite(mp) and math.isfinite(bp) else float("nan")
        d_mrr = mmrr - bmrr if math.isfinite(mmrr) and math.isfinite(bmrr) else float("nan")
        d_ndcg = (
            mnd - bnd if math.isfinite(mnd) and math.isfinite(bnd) else None
        )
        if mh >= 0.5 and bh < 0.5:
            cell = "moe_only"
        elif mh < 0.5 and bh >= 0.5:
            cell = "bc3_only"
        elif mh >= 0.5 and bh >= 0.5:
            cell = "both"
        else:
            cell = "neither"
        cells[cell] += 1
        genome = metadata_by_id.get(qid, {}).get("genome_id", "unknown")
        per_genome[genome][cell] += 1
        mm_win = is_multi_metric_moe_win(
            mh, bh,
            d_prec if math.isfinite(d_prec) else -1.0,
            d_mrr if math.isfinite(d_mrr) else -1.0,
            d_ndcg,
        )
        if mm_win:
            multi += 1
            per_genome[genome]["multi_metric_moe_win"] += 1
        meta = metadata_by_id.get(qid, {})
        joined.append({
            "query_cds_id": qid,
            "genome_id": genome,
            "genus": meta.get("genus", ""),
            "cell": cell,
            "moe_hit_at_10": f"{mh:.0f}" if math.isfinite(mh) else "",
            "bc3_hit_at_10": f"{bh:.0f}" if math.isfinite(bh) else "",
            "delta_precision_at_10": f"{d_prec:.6f}" if math.isfinite(d_prec) else "",
            "delta_rr_first_hit": f"{d_mrr:.6f}" if math.isfinite(d_mrr) else "",
            "delta_ndcg_at_10": (
                f"{d_ndcg:.6f}" if d_ndcg is not None and math.isfinite(d_ndcg) else ""
            ),
            "multi_metric_moe_win": "1" if mm_win else "0",
            "gc_content": meta.get("gc_content", ""),
            "nt_length": meta.get("nt_length", meta.get("cds_length", "")),
            "broad_label": meta.get("broad_label", ""),
            "query_label_moe": m.get("query_label", ""),
            "query_label_bc3": b.get("query_label", ""),
        })
    n = len(qids)
    return {
        "status": "ok",
        "n": n,
        "moe_only": cells["moe_only"],
        "bc3_only": cells["bc3_only"],
        "both": cells["both"],
        "neither": cells["neither"],
        "rates": {
            k: cells[k] / n for k in ("moe_only", "bc3_only", "both", "neither")
        },
        "multi_metric_moe_wins": multi,
        "multi_metric_moe_win_rate": multi / n,
        "per_genome": {
            g: dict(c) for g, c in sorted(per_genome.items())
        },
        "n_genomes_with_moe_only": sum(
            1 for c in per_genome.values() if c.get("moe_only", 0) > 0
        ),
        "n_genomes_with_multi_metric": sum(
            1 for c in per_genome.values() if c.get("multi_metric_moe_win", 0) > 0
        ),
        "joined": joined,
    }


def enrichment_summary(joined: list[dict], cell: str, min_n: int = 20) -> dict:
    subset = [r for r in joined if r["cell"] == cell]
    if not subset:
        return {"n": 0}
    by_broad = Counter(r["broad_label"] for r in subset if r["broad_label"])
    by_genome = Counter(r["genome_id"] for r in subset)
    return {
        "n": len(subset),
        "by_genome": dict(by_genome),
        "by_broad_label": {
            k: v for k, v in by_broad.most_common() if v >= 1
        },
        "broad_labels_ge_min_n": {
            k: v for k, v in by_broad.items() if v >= min_n
        },
    }


def decide_confirmation_arm(blocks: dict[str, dict]) -> dict:
    """Hypothesis only: multi-genome + multi-metric niche across focus views."""
    niches = []
    for key, block in blocks.items():
        if block.get("status") != "ok":
            continue
        if (
            block["n_genomes_with_multi_metric"] >= MIN_GENOMES_WITH_MULTI_METRIC_MOE
            and block["multi_metric_moe_wins"] >= MIN_MULTI_METRIC_MOE_WINS
        ):
            niches.append({
                "block": key,
                "multi_metric_moe_wins": block["multi_metric_moe_wins"],
                "n_genomes": block["n_genomes_with_multi_metric"],
                "moe_only": block["moe_only"],
            })
    if not niches:
        return {
            "confirmation_arm": "none",
            "implied_stack_hypothesis": "DIAMOND_BC3",
            "locked_moe_view": None,
            "niche_thresholds": {
                "min_genomes_with_multi_metric": MIN_GENOMES_WITH_MULTI_METRIC_MOE,
                "min_multi_metric_moe_wins": MIN_MULTI_METRIC_MOE_WINS,
            },
            "rationale": (
                "No multi-genome, multi-metric MoE niche on this panel. "
                "Do not carry routing into a MoE-before-BC3 confirmation arm."
            ),
        }
    # Prefer the confirmatory geometry view if it qualifies; else full F7.
    preferred = None
    for cand in CANDIDATE_MOE_GAP_VIEWS:
        for n in niches:
            if n["block"].startswith(f"{cand}|"):
                preferred = cand
                break
        if preferred:
            break
    if preferred is None:
        preferred = niches[0]["block"].split("|", 1)[0]
    view = lock_moe_gap_view(preferred)
    return {
        "confirmation_arm": "DIAMOND_MoE_BC3",
        "implied_stack_hypothesis": "DIAMOND_MoE_BC3",
        "locked_moe_view": view,
        "niches": niches,
        "niche_thresholds": {
            "min_genomes_with_multi_metric": MIN_GENOMES_WITH_MULTI_METRIC_MOE,
            "min_multi_metric_moe_wins": MIN_MULTI_METRIC_MOE_WINS,
        },
        "rationale": (
            f"Hypothesis only: multi-metric MoE wins replicate across genomes "
            f"for {view}. Preregister Phase 2 confirmation of DIAMOND→MoE→BC3 "
            f"on sealed panel; do not ship from Phase 1C alone."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--broad-per-query", type=Path, required=True)
    p.add_argument("--family-per-query", type=Path, default=None)
    p.add_argument("--metadata", type=Path, default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument(
        "--g1-json", type=Path,
        default=Path("phase0/reports/geometry_retrieval_summary.json"),
    )
    p.add_argument("--artifact-manifest", type=Path, default=None)
    p.add_argument("--focus-views", default="F7_pca20,F7")
    p.add_argument("--control-view", default=CONTROL_VIEW)
    p.add_argument("--identity", default="hard")
    p.add_argument("--supporting-identity", default="very_hard")
    p.add_argument(
        "--output", type=Path,
        default=Path("phase0/reports/moe_win_harm_audit.md"),
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.artifact_manifest and args.artifact_manifest.is_file():
        man = json.loads(args.artifact_manifest.read_text())
        if not man.get("audit_ready"):
            LOG.error(
                "artifact manifest audit_ready=false; missing=%s",
                man.get("missing_required"),
            )
            return 1

    if not args.broad_per_query.is_file():
        LOG.error("missing broad per-query %s", args.broad_per_query)
        return 1
    if not args.metadata.is_file():
        LOG.error("missing metadata %s", args.metadata)
        return 1

    g1 = {}
    if args.g1_json.is_file():
        g1 = json.loads(args.g1_json.read_text())
    expected_commit = g1.get("code_commit")
    expected_panel = g1.get("panel_fingerprint_sha256")

    focus = [v.strip() for v in args.focus_views.split(",") if v.strip()]
    for v in focus:
        if v not in CANDIDATE_MOE_GAP_VIEWS:
            LOG.warning("focus view %s not in candidate MoE gap views", v)

    broad_rows = _rows(args.broad_per_query)
    try:
        validate_provenance(
            broad_rows, expected_commit=expected_commit, expected_panel=expected_panel,
        )
    except ValueError as exc:
        LOG.error("%s", exc)
        return 1

    meta_rows = _rows(args.metadata)
    metadata_by_id = {r["cds_id"]: r for r in meta_rows if r.get("cds_id")}

    identities = [args.identity]
    if args.supporting_identity and args.supporting_identity != args.identity:
        identities.append(args.supporting_identity)

    label_files = [("broad", args.broad_per_query)]
    if args.family_per_query and args.family_per_query.is_file():
        label_files.append(("family", args.family_per_query))

    blocks: dict[str, dict] = {}
    all_joined: list[dict] = []
    for label_field, path in label_files:
        rows = _rows(path) if path != args.broad_per_query else broad_rows
        if path != args.broad_per_query:
            try:
                validate_provenance(
                    rows, expected_commit=expected_commit,
                    expected_panel=expected_panel,
                )
            except ValueError as exc:
                LOG.error("%s", exc)
                return 1
        for identity in identities:
            indexed = index_per_query(
                rows,
                views=set(focus) | {args.control_view},
                identity=identity,
                label_field=label_field,
            )
            bc3 = indexed.get(args.control_view, {})
            for view in focus:
                key = f"{view}|{label_field}|{identity}"
                block = paired_contingency(
                    indexed.get(view, {}), bc3, metadata_by_id,
                )
                block["focus_view"] = view
                block["label_field"] = label_field
                block["identity"] = identity
                block["enrichment_moe_only"] = enrichment_summary(
                    block["joined"], "moe_only",
                )
                block["enrichment_bc3_only"] = enrichment_summary(
                    block["joined"], "bc3_only",
                )
                for row in block["joined"]:
                    row["focus_view"] = view
                    row["label_field"] = label_field
                    row["identity"] = identity
                    all_joined.append(row)
                # drop bulky joined from JSON block (kept in TSV)
                slim = {k: v for k, v in block.items() if k != "joined"}
                blocks[key] = slim

    # Primary decision uses hard · broad for each focus view
    primary_blocks = {
        k: v for k, v in blocks.items()
        if v.get("label_field") == "broad" and v.get("identity") == args.identity
    }
    decision = decide_confirmation_arm(primary_blocks)

    joined_path = args.output.with_name("moe_win_harm_joined_per_query.tsv")
    if all_joined:
        fields = list(all_joined[0].keys())
        with open(joined_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
            writer.writeheader()
            writer.writerows(all_joined)

    sidecar = {
        "claim": "moe_win_harm_audit",
        "exploratory": True,
        "not_a_pass_metric": True,
        "banner": BANNER,
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "g1_code_commit": expected_commit,
        "panel_fingerprint_sha256": expected_panel,
        "input_sha256": {
            "broad_per_query": file_sha256(args.broad_per_query),
            "metadata": file_sha256(args.metadata),
            **({
                "family_per_query": file_sha256(args.family_per_query),
            } if args.family_per_query and args.family_per_query.is_file() else {}),
        },
        "blocks": blocks,
        "decision": decision,
        "science_lead_tip": {
            "initials": None,
            "date": None,
            "required_before_moe_before_bc3_addendum": True,
        },
    }
    json_path = args.output.with_suffix(".json")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(sidecar, indent=2) + "\n")

    lines = [
        "# MoE win/harm audit (Phase 1C exploratory)",
        "",
        f"**Generated:** {sidecar['generated_utc']}",
        f"**code_commit:** `{sidecar['code_commit']}`",
        f"**G1 commit:** `{expected_commit}`",
        "",
        "## Banner",
        "",
        "```",
        BANNER,
        "```",
        "",
        "## Implied Phase 2 confirmation arm (not product lock)",
        "",
        f"- confirmation_arm: `{decision['confirmation_arm']}`",
        f"- implied_stack_hypothesis: `{decision['implied_stack_hypothesis']}`",
        f"- locked_moe_view: `{decision.get('locked_moe_view')}`",
        f"- rationale: {decision['rationale']}",
        "",
        "Science-lead tip/date required on this report before any "
        "DIAMOND→MoE→BC3 Phase 2 addendum.",
        "",
        "## Contingency tables",
        "",
        "| block | n | MoE-only | BC3-only | both | neither | multi-metric MoE wins | genomes w/ multi |",
        "|-------|--:|---------:|---------:|-----:|--------:|----------------------:|-----------------:|",
    ]
    for key, block in sorted(blocks.items()):
        if block.get("status") != "ok":
            lines.append(f"| `{key}` | 0 | — | — | — | — | — | incomplete |")
            continue
        lines.append(
            f"| `{key}` | {block['n']} | {block['moe_only']} | {block['bc3_only']} | "
            f"{block['both']} | {block['neither']} | {block['multi_metric_moe_wins']} | "
            f"{block['n_genomes_with_multi_metric']} |"
        )
    lines.extend([
        "",
        "## Per-genome MoE-only (hard · broad)",
        "",
    ])
    for key, block in sorted(primary_blocks.items()):
        lines.append(f"### `{key}`")
        lines.append("")
        lines.append("| genome | moe_only | bc3_only | both | neither | multi |")
        lines.append("|--------|---------:|---------:|-----:|--------:|------:|")
        for genome, counts in block.get("per_genome", {}).items():
            lines.append(
                f"| {genome} | {counts.get('moe_only', 0)} | "
                f"{counts.get('bc3_only', 0)} | {counts.get('both', 0)} | "
                f"{counts.get('neither', 0)} | "
                f"{counts.get('multi_metric_moe_win', 0)} |"
            )
        lines.append("")
    lines.extend([
        f"Joined TSV: `{joined_path}`",
        f"JSON sidecar: `{json_path}`",
        "",
    ])
    args.output.write_text("\n".join(lines) + "\n")
    LOG.info("wrote %s decision=%s", args.output, decision["confirmation_arm"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
