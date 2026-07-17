#!/usr/bin/env python3
"""Summarize Phase 1C geometry / ablation retrieval (paired vs BC3_aa).

Answers RQ-G1: does ``F7_pca20`` (and supporting ablations / PCA ranks)
beat BC3_aa on leave_genus · hard · hit@10?

Consumes per-query TSV from ``08_retrieval.py`` (must include ``label_field``).
Writes markdown + JSON sidecar for ``41_geometry_residual_decision.py``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.paired_stats import bootstrap_delta, sign_test  # noqa: E402
from lib.phase1c_geometry_config import (  # noqa: E402
    CONTROL_VIEW, PRIMARY_VIEW, VIEW_SPECS, retrieval_view_ids,
)
from lib.provenance import git_head_sha, utc_now  # noqa: E402


def _rows(path: Path) -> list[dict[str, str]]:
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _view(r: dict[str, str]) -> str:
    return r.get("feature_view") or r.get("baseline_name", "")


def _map(
    rows: list[dict[str, str]],
    *,
    view: str,
    field: str,
    split: str,
    identity: str,
    label_field: str,
) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        if r.get("split_policy") != split:
            continue
        if r.get("identity_setting") != identity:
            continue
        if r.get("label_field", label_field) != label_field:
            continue
        if _view(r) != view:
            continue
        if r.get("scored", "1") != "1":
            continue
        raw = r.get(field, "")
        qid = r.get("query_cds_id", "")
        if not qid or raw == "":
            continue
        out[qid] = float(raw)
    return out


def paired(
    rows, focus, control, field, split, identity, label_field,
    *, full_inference: bool = True,
):
    a = _map(
        rows, view=focus, field=field, split=split, identity=identity,
        label_field=label_field,
    )
    b = _map(
        rows, view=control, field=field, split=split, identity=identity,
        label_field=label_field,
    )
    qids = sorted(set(a) & set(b))
    if not qids:
        return None
    aa = [a[q] for q in qids]
    bb = [b[q] for q in qids]
    if full_inference:
        d, lo, hi = bootstrap_delta(aa, bb)
        w, l, t, p = sign_test(aa, bb)
    else:
        d = sum(float(a) - float(b) for a, b in zip(aa, bb)) / len(aa)
        lo = hi = p = float("nan")
        w = l = t = 0
    return {
        "n": len(qids),
        "mean_focus": sum(aa) / len(aa),
        "mean_control": sum(bb) / len(bb),
        "delta": d,
        "ci_lo": lo,
        "ci_hi": hi,
        "wins": w,
        "losses": l,
        "ties": t,
        "p_sign": p,
        "qids": qids,
        "focus_values": aa,
        "control_values": bb,
    }


def clustered_by_genome(
    block: dict, genome_by_id: dict[str, str], *, n_boot: int = 4000, seed: int = 7,
) -> dict:
    grouped: dict[str, list[float]] = defaultdict(list)
    for qid, focus, control in zip(
        block["qids"], block["focus_values"], block["control_values"],
    ):
        genome = genome_by_id.get(qid, "")
        if genome:
            grouped[genome].append(float(focus) - float(control))
    means = {genome: sum(vals) / len(vals) for genome, vals in grouped.items()}
    genomes = sorted(means)
    if not genomes:
        return {"n_genomes": 0, "delta": None, "ci_lo": None, "ci_hi": None}
    delta = sum(means.values()) / len(means)
    rng = random.Random(seed)
    draws = []
    for _ in range(n_boot):
        sampled = [means[rng.choice(genomes)] for _ in genomes]
        draws.append(sum(sampled) / len(sampled))
    draws.sort()
    wins = sum(value > 0 for value in means.values())
    losses = sum(value < 0 for value in means.values())
    ties = len(means) - wins - losses
    return {
        "n_genomes": len(genomes), "delta": delta,
        "ci_lo": draws[int(0.025 * len(draws))],
        "ci_hi": draws[int(0.975 * len(draws))],
        "wins": wins, "losses": losses, "ties": ties,
        "per_genome_delta": means,
    }


def macro_by_label(
    rows: list[dict[str, str]], block: dict, *,
    focus: str, control: str, identity: str, label_field: str, min_queries: int,
    precision_block: dict | None = None,
) -> dict:
    labels = {
        r.get("query_cds_id", ""): r.get("query_label", "")
        for r in rows
        if r.get("identity_setting") == identity
        and r.get("label_field", label_field) == label_field
        and _view(r) in {focus, control}
    }
    grouped_focus: dict[str, list[float]] = defaultdict(list)
    grouped_control: dict[str, list[float]] = defaultdict(list)
    for qid, a, b in zip(
        block["qids"], block["focus_values"], block["control_values"],
    ):
        if labels.get(qid):
            grouped_focus[labels[qid]].append(float(a))
            grouped_control[labels[qid]].append(float(b))
    eligible = {
        label for label, vals in grouped_focus.items() if len(vals) >= min_queries
    }
    focus_hit = {
        label: sum(grouped_focus[label]) / len(grouped_focus[label])
        for label in eligible
    }
    control_hit = {
        label: sum(grouped_control[label]) / len(grouped_control[label])
        for label in eligible
    }
    precision_focus: dict[str, list[float]] = defaultdict(list)
    precision_control: dict[str, list[float]] = defaultdict(list)
    if precision_block is not None:
        for qid, a, b in zip(
            precision_block["qids"],
            precision_block["focus_values"],
            precision_block["control_values"],
        ):
            if labels.get(qid) in eligible:
                precision_focus[labels[qid]].append(float(a))
                precision_control[labels[qid]].append(float(b))
    macro_focus_precision = (
        sum(sum(precision_focus[label]) / len(precision_focus[label])
            for label in eligible) / len(eligible)
        if eligible and all(precision_focus[label] for label in eligible) else None
    )
    macro_control_precision = (
        sum(sum(precision_control[label]) / len(precision_control[label])
            for label in eligible) / len(eligible)
        if eligible and all(precision_control[label] for label in eligible) else None
    )
    macro_focus_hit = sum(focus_hit.values()) / len(eligible) if eligible else None
    macro_control_hit = sum(control_hit.values()) / len(eligible) if eligible else None
    return {
        "n_labels": len(eligible),
        "min_queries": min_queries,
        "descriptive": True,
        "macro_hit_focus": macro_focus_hit,
        "macro_hit_control": macro_control_hit,
        "delta": (
            macro_focus_hit - macro_control_hit if eligible else None
        ),
        "macro_precision_focus": macro_focus_precision,
        "macro_precision_control": macro_control_precision,
        "macro_precision_delta": (
            macro_focus_precision - macro_control_precision
            if macro_focus_precision is not None
            and macro_control_precision is not None else None
        ),
        "per_label_delta": {
            label: focus_hit[label] - control_hit[label] for label in eligible
        },
    }


def attrition(
    rows: list[dict[str, str]], *, view: str, identity: str, label_field: str,
    k: int = 10,
) -> dict[str, int]:
    selected = [
        r for r in rows
        if _view(r) == view
        and r.get("identity_setting") == identity
        and r.get("label_field", label_field) == label_field
    ]
    available = [
        int(r.get("n_postmask_available", "0") or 0) for r in selected
    ]
    return {
        "n_before_identity": len(selected),
        "n_zero_positive": sum(
            int(r.get("n_relevant_available", "0") or 0) == 0 for r in selected
        ),
        "n_zero": sum(value == 0 for value in available),
        "n_1_to_9": sum(0 < value < k for value in available),
        "n_at_least_10": sum(value >= k for value in available),
    }


def validate_per_query_contract(
    rows: list[dict[str, str]], *, commit: str, panel_fingerprint: str,
    split: str,
) -> dict[str, str]:
    """Validate provenance and common-atlas comparability before summarizing."""
    atlas_by_endpoint: dict[str, set[str]] = defaultdict(set)
    paths_by_endpoint: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row.get("code_commit") != commit:
            raise ValueError("per-query rows have stale/missing code_commit")
        if row.get("panel_fingerprint_sha256") != panel_fingerprint:
            raise ValueError("per-query rows have stale/missing panel fingerprint")
        if row.get("split_policy") != split:
            raise ValueError("per-query rows have incompatible split policy")
        view = _view(row)
        expected_preprocessing = VIEW_SPECS.get(view, {}).get("preprocessing")
        if expected_preprocessing and row.get("preprocessing") != expected_preprocessing:
            raise ValueError(f"wrong preprocessing provenance for {view}")
        atlas_hash = row.get("atlas_set_sha256", "")
        if not atlas_hash:
            raise ValueError("per-query rows lack atlas_set_sha256")
        endpoint = f"{row.get('label_field', '')}__{row.get('identity_setting', '')}"
        atlas_by_endpoint[endpoint].add(atlas_hash)
        if row.get("atlas_ids_path"):
            paths_by_endpoint[endpoint].add(row["atlas_ids_path"])
    incompatible = {
        endpoint: hashes for endpoint, hashes in atlas_by_endpoint.items()
        if len(hashes) != 1
    }
    if incompatible:
        raise ValueError(f"views used unequal atlas pools: {incompatible}")
    for endpoint, paths in paths_by_endpoint.items():
        if len(paths) != 1:
            raise ValueError(f"multiple atlas-ID artifacts for {endpoint}: {paths}")
        path = Path(next(iter(paths)))
        if not path.is_file():
            raise ValueError(f"missing atlas-ID artifact: {path}")
        ids = [
            line.strip() for line in path.read_text().splitlines()
            if line.strip() and line.strip() != "cds_id"
        ]
        if hashlib.sha256(
            ("\n".join(sorted(ids)) + "\n").encode()
        ).hexdigest() not in atlas_by_endpoint[endpoint]:
            raise ValueError(f"atlas-ID artifact hash mismatch: {path}")
    return {
        endpoint: next(iter(hashes)) for endpoint, hashes in atlas_by_endpoint.items()
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-query", type=Path, action="append", default=[],
                   help="Repeatable per-query TSVs (broad and/or family runs).")
    default_focus = ",".join(
        view for view in retrieval_view_ids() if view != CONTROL_VIEW
    )
    p.add_argument("--focus-views", default=default_focus,
                   help="Comma-separated MoE views to compare vs control.")
    p.add_argument("--control-view", default=CONTROL_VIEW)
    p.add_argument("--split", default="leave_genus")
    p.add_argument("--identity", default="hard")
    p.add_argument("--supporting-identity", default="very_hard")
    p.add_argument("--primary-focus", default=PRIMARY_VIEW,
                   help="Confirmatory G1 view (prereg).")
    p.add_argument("--features-dir", type=Path, default=Path("phase0/features"))
    p.add_argument("--min-macro-label-queries", type=int, default=20)
    p.add_argument("--metadata", type=Path,
                   default=Path("phase0/cds/cds_metadata.tsv"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/geometry_retrieval_summary.md"))
    args = p.parse_args(argv)

    if not args.per_query:
        print("ERROR: pass at least one --per-query", file=sys.stderr)
        return 1
    if not args.metadata.is_file():
        print(f"ERROR: missing metadata {args.metadata}", file=sys.stderr)
        return 1

    rows: list[dict[str, str]] = []
    for path in args.per_query:
        if not path.is_file():
            print(f"ERROR: missing {path}", file=sys.stderr)
            return 1
        rows.extend(_rows(path))
    if not rows:
        print("ERROR: empty per-query input", file=sys.stderr)
        return 1
    commit = git_head_sha(_HERE.parents[1]) or ""
    panel_fingerprint = hashlib.sha256(args.metadata.read_bytes()).hexdigest()
    try:
        atlas_hashes = validate_per_query_contract(
            rows, commit=commit, panel_fingerprint=panel_fingerprint,
            split=args.split,
        )
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    focuses = [v.strip() for v in args.focus_views.split(",") if v.strip()]
    metadata_rows = _rows(args.metadata)
    genome_by_id = {
        row["cds_id"]: row.get("genome_id", "") for row in metadata_rows
    }
    identities = [args.identity]
    if args.supporting_identity and args.supporting_identity not in identities:
        identities.append(args.supporting_identity)
    lines = [
        "# Geometry / ablation retrieval summary (Phase 1C · RQ-G1)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{commit}`",
        f"**primary setting:** `{args.split}` · `{args.identity}` · "
        f"control=`{args.control_view}`",
        f"**supporting identity:** `{args.supporting_identity}`",
        f"**primary confirmatory view:** `{args.primary_focus}`",
        "",
        "## Research question",
        "",
        "Does dim-matched PCA (`F7_pca20`) and/or pre-registered block ablations beat "
        "BC3_aa on leave_genus · hard · hit@10 (broad primary; family supporting)?",
        "",
        "Win rule: Δ>0, CI_lo>0, p(sign)<0.05, n≥500.",
        "",
    ]

    comparisons: dict[str, dict] = {}
    primary_broad_win = False
    primary_family_win = False
    primary_n = 0
    primary_present = False

    for identity in identities:
        lines.extend([f"## Identity: `{identity}`", ""])
        for label_tag in ("broad", "family"):
            lines.extend([
                f"### Label: `{label_tag}`",
                "",
                "| view | role/preprocessing | EVR | n | hit@10 view | hit@10 BC3 | "
                "Δ | 95% CI | p(sign) | prec@10 Δ | global MRR Δ | "
                "nDCG@10 Δ | gate |",
                "|------|--------------------|----:|--:|-----------:|-------------:|"
                "--:|--------|--------:|---------:|------:|----------:|-----:|",
            ])
            any_row = False
            robustness_rows = []
            for focus in focuses:
                hit = paired(
                    rows, focus, args.control_view, "hit_at_10",
                    args.split, identity, label_tag,
                )
                if hit is None:
                    continue
                any_row = True
                prec = paired(
                    rows, focus, args.control_view, "precision_at_10",
                    args.split, identity, label_tag,
                    full_inference=False,
                )
                mrr = paired(
                    rows, focus, args.control_view, "rr_first_hit",
                    args.split, identity, label_tag,
                    full_inference=False,
                )
                ndcg = paired(
                    rows, focus, args.control_view, "ndcg_at_10",
                    args.split, identity, label_tag,
                    full_inference=False,
                )
                win = (
                    hit["delta"] > 0
                    and hit["ci_lo"] > 0
                    and hit["p_sign"] < 0.05
                )
                # Only the locked hard/broad/PCA-20 endpoint is a gate.
                hit_win = (
                    win and hit["n"] >= 500
                    and identity == args.identity
                    and label_tag == "broad"
                    and focus == args.primary_focus
                )
                clustered = clustered_by_genome(hit, genome_by_id)
                macro = macro_by_label(
                    rows, hit, focus=focus, control=args.control_view,
                    identity=identity, label_field=label_tag,
                    min_queries=args.min_macro_label_queries,
                    precision_block=prec,
                )
                focus_attrition = attrition(
                    rows, view=focus, identity=identity, label_field=label_tag,
                )
                control_attrition = attrition(
                    rows, view=args.control_view, identity=identity,
                    label_field=label_tag,
                )
                spec = VIEW_SPECS.get(focus, {})
                prov_path = args.features_dir / f"{focus}.provenance.json"
                evr = None
                if prov_path.is_file():
                    evr = json.loads(prov_path.read_text()).get(
                        "explained_variance_ratio_cumsum"
                    )
                key = f"{focus}__{label_tag}__{identity}"
                comparisons[key] = {
                    "focus": focus, "label": label_tag, "identity": identity,
                    "role": spec.get("role"), "preprocessing": spec.get("preprocessing"),
                    "evr": evr, "n": hit["n"],
                    "mean_focus": hit["mean_focus"],
                    "mean_control": hit["mean_control"],
                    "delta": hit["delta"], "ci_lo": hit["ci_lo"],
                    "ci_hi": hit["ci_hi"], "p_sign": hit["p_sign"],
                    "confirmatory_hit_win": hit_win,
                    "clustered_by_genome": clustered,
                    "macro_by_label": macro,
                    "focus_attrition": focus_attrition,
                    "control_attrition": control_attrition,
                }
                if (
                    focus == args.primary_focus and identity == args.identity
                    and label_tag == "broad"
                ):
                    primary_present = True
                    primary_broad_win = hit_win
                    primary_n = hit["n"]
                if (
                    focus == args.primary_focus and identity == args.identity
                    and label_tag == "family"
                ):
                    primary_family_win = win and hit["n"] >= 500

                prec_d = f"{prec['delta']:.4f}" if prec else "—"
                mrr_d = f"{mrr['delta']:.4f}" if mrr else "—"
                ndcg_d = f"{ndcg['delta']:.4f}" if ndcg else "—"
                evr_text = f"{evr:.3f}" if evr is not None else "—"
                role = f"{spec.get('role', 'supporting')}/{spec.get('preprocessing', 'standardize')}"
                lines.append(
                    f"| `{focus}` | {role} | {evr_text} | {hit['n']} | "
                    f"{hit['mean_focus']:.4f} | {hit['mean_control']:.4f} | "
                    f"{hit['delta']:.4f} | [{hit['ci_lo']:.4f}, "
                    f"{hit['ci_hi']:.4f}] | {hit['p_sign']:.4g} | {prec_d} | "
                    f"{mrr_d} | {ndcg_d} | {'YES' if hit_win else '—'} |"
                )
                robustness_rows.append(
                    (focus, clustered, macro, focus_attrition, control_attrition)
                )
            if not any_row:
                lines.append("| — | — | — | — | — | — | — | — | — | — | — | — | — |")
            lines.extend([
                "",
                "| view | genome Δ [95% CI] | genome W/L/T | macro-label Δ "
                f"(labels, min n={args.min_macro_label_queries}) | "
                "view n / zero-positive / zero-neighbor / 1–9 / ≥10 | "
                "BC3 n / zero-positive / zero-neighbor / 1–9 / ≥10 |",
                "|------|-------------------|--------------|-------------------------|"
                "----------------------------|----------------------------|",
            ])
            for (
                focus, clustered, macro, focus_attrition, control_attrition
            ) in robustness_rows:
                if clustered["delta"] is None:
                    cluster_text = "—"
                    wlt = "—"
                else:
                    cluster_text = (
                        f"{clustered['delta']:.4f} [{clustered['ci_lo']:.4f}, "
                        f"{clustered['ci_hi']:.4f}]"
                    )
                    wlt = (
                        f"{clustered['wins']}/{clustered['losses']}/"
                        f"{clustered['ties']}"
                    )
                macro_precision_text = (
                    f"{macro['macro_precision_delta']:.4f}"
                    if macro["macro_precision_delta"] is not None else "—"
                )
                macro_text = (
                    f"hit {macro['macro_hit_focus']:.4f}/"
                    f"{macro['macro_hit_control']:.4f}, "
                    f"Δ={macro['delta']:.4f}; prec Δ="
                    f"{macro_precision_text} "
                    f"({macro['n_labels']})"
                    if macro["delta"] is not None else "—"
                )
                lines.append(
                    f"| `{focus}` | {cluster_text} | {wlt} | {macro_text} | "
                    f"{focus_attrition['n_before_identity']} / "
                    f"{focus_attrition['n_zero_positive']} / "
                    f"{focus_attrition['n_zero']} / "
                    f"{focus_attrition['n_1_to_9']} / "
                    f"{focus_attrition['n_at_least_10']} | "
                    f"{control_attrition['n_before_identity']} / "
                    f"{control_attrition['n_zero_positive']} / "
                    f"{control_attrition['n_zero']} / "
                    f"{control_attrition['n_1_to_9']} / "
                    f"{control_attrition['n_at_least_10']} |"
                )
            lines.append("")

    powered = primary_n >= 500
    complete = primary_present
    status = (
        "incomplete" if not complete
        else "underpowered" if not powered
        else "pass" if primary_broad_win
        else "fail"
    )
    lines.extend([
        "## G1 gate (confirmatory)",
        "",
        f"- Primary view: `{args.primary_focus}` · broad · n={primary_n}",
        f"- G1 broad hit@10 win: **{'YES' if primary_broad_win else 'NO'}**",
        f"- G1 family supporting win: **{'YES' if primary_family_win else 'NO'}**",
        f"- G1 status: **{status}**",
        "",
        "Ablation / alternate PCA ranks are supporting unless a dated addendum "
        "promotes them.",
        "",
    ])

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    sidecar = {
        "claim": "G1",
        "primary_focus": args.primary_focus,
        "control": args.control_view,
        "split": args.split,
        "identity": args.identity,
        "supporting_identities": identities[1:],
        "view_specs": {
            view: VIEW_SPECS.get(view, {}) for view in focuses
        },
        "g1_broad_win": primary_broad_win,
        "g1_family_win": primary_family_win,
        "n_scored_primary_broad": primary_n,
        "primary_comparison_present": primary_present,
        "complete": complete,
        "powered": powered,
        "status": status,
        "comparisons": comparisons,
        "per_query_inputs": [str(p) for p in args.per_query],
        "panel_fingerprint_sha256": panel_fingerprint,
        "atlas_set_sha256_by_endpoint": atlas_hashes,
        "code_commit": commit,
        "generated_utc": utc_now(),
    }
    args.output.with_suffix(".json").write_text(json.dumps(sidecar, indent=2) + "\n")
    print(f"wrote {args.output}")
    print(f"G1_broad_win={primary_broad_win} G1_family_win={primary_family_win}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
