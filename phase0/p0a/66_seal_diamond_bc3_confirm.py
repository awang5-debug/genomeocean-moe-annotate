#!/usr/bin/env python3
"""Package Workstream B confirmation seal for literal DIAMOND_BC3.

Reads confirmation eval (47) + decision (48) + stitch provenance and writes
``phase2_diamond_bc3_confirm.{json,md}`` with side-by-side DIAMOND_only vs
DIAMOND_BC3, calibration SHA, remote-identity supporting block, and claim
boundaries (no MoE reopen).
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("seal_diamond_bc3")


def _fmt(x) -> str:
    if isinstance(x, float):
        return f"{x:.4f}"
    if x is None:
        return "—"
    return str(x)


def _method_block(methods: dict, *names: str) -> dict | None:
    for n in names:
        if n in methods and methods[n]:
            return methods[n]
    return None


def bc3_fill_stratum(
    diamond_broad: dict,
    stack_broad: dict,
    stitch_prov: dict | None,
    *,
    stack_rows: list[dict] | None = None,
) -> dict:
    """Precision among BC3 gap fills (reviewer C4 honesty).

    Prefer row-level ``stack_source=bc3_gap`` when provided; else derive from
    ``(stack_n_correct - diamond_n_correct) / n_stack_bc3_fill``.
    """
    n_fill = None
    n_correct = None
    source = "derived_from_eval_counts"

    if stack_rows is not None:
        fills = [
            r for r in stack_rows
            if r.get("method") == "DIAMOND_BC3"
            and str(r.get("stack_source", "")).strip() == "bc3_gap"
            and str(r.get("abstain", "")).lower() not in {"1", "true", "yes"}
            and (r.get("predicted_broad_label") or "").strip()
            and (r.get("true_broad_label") or "").strip()
        ]
        n_fill = len(fills)
        n_correct = sum(
            1 for r in fills
            if r.get("predicted_broad_label") == r.get("true_broad_label")
        )
        source = "stack_source_bc3_gap_rows"

    if n_fill is None:
        stats = (stitch_prov or {}).get("stats") or {}
        n_fill = stats.get("n_stack_bc3_fill")
        d_ok = diamond_broad.get("n_correct")
        s_ok = stack_broad.get("n_correct")
        if n_fill is None:
            # Fallback: coverage lift ≈ BC3 fills among called rows
            d_called = diamond_broad.get("n_called")
            s_called = stack_broad.get("n_called")
            if isinstance(d_called, (int, float)) and isinstance(s_called, (int, float)):
                n_fill = int(s_called) - int(d_called)
                source = "derived_from_n_called_delta"
        if (
            isinstance(n_fill, (int, float))
            and n_fill > 0
            and isinstance(d_ok, (int, float))
            and isinstance(s_ok, (int, float))
        ):
            n_correct = int(s_ok) - int(d_ok)
            n_fill = int(n_fill)
        else:
            return {
                "status": "incomplete",
                "n_fill": n_fill,
                "n_correct": None,
                "precision": None,
                "source": source,
                "note": "Missing stitch fill count or method n_correct.",
            }

    prec = (n_correct / n_fill) if n_fill else None
    return {
        "status": "ok" if n_fill and n_correct is not None else "incomplete",
        "n_fill": n_fill,
        "n_correct": n_correct,
        "precision": prec,
        "source": source,
        "note": (
            "BC3-on-gaps fill precision. Overall DIAMOND_BC3 precision is "
            "DIAMOND-carried; do not read pooled stack prec as gap-fill quality."
        ),
    }


def _remote_empty(block: dict | None) -> bool:
    b = (block or {}).get("remote_le_35_broad") or {}
    return not b.get("n_eligible")


def build_package(
    *,
    confirm: dict,
    decision: dict,
    stitch_prov: dict | None,
    stack_rows: list[dict] | None = None,
    remote_prov: dict | None = None,
) -> dict:
    methods = confirm.get("methods") or {}
    diamond = _method_block(methods, "DIAMOND", "DIAMOND_only", "DIAMOND_blastp")
    stack = _method_block(methods, "DIAMOND_BC3")
    diamond_broad = (diamond or {}).get("broad") or {}
    stack_broad = (stack or {}).get("broad") or {}
    diamond_remote = (diamond or {}).get("remote_le_35_broad") or {}
    stack_remote = (stack or {}).get("remote_le_35_broad") or {}

    vs = {
        "DIAMOND_only_broad_precision": diamond_broad.get("precision"),
        "DIAMOND_only_broad_coverage": diamond_broad.get("coverage"),
        "DIAMOND_BC3_broad_precision": stack_broad.get("precision"),
        "DIAMOND_BC3_broad_coverage": stack_broad.get("coverage"),
        "coverage_lift_bc3_minus_only": None,
        "precision_delta_bc3_minus_only": None,
    }
    if (
        isinstance(stack_broad.get("coverage"), (int, float))
        and isinstance(diamond_broad.get("coverage"), (int, float))
    ):
        vs["coverage_lift_bc3_minus_only"] = (
            float(stack_broad["coverage"]) - float(diamond_broad["coverage"])
        )
    if (
        isinstance(stack_broad.get("precision"), (int, float))
        and isinstance(diamond_broad.get("precision"), (int, float))
    ):
        vs["precision_delta_bc3_minus_only"] = (
            float(stack_broad["precision"]) - float(diamond_broad["precision"])
        )

    fill = bc3_fill_stratum(
        diamond_broad, stack_broad, stitch_prov, stack_rows=stack_rows,
    )
    remote_empty = _remote_empty(diamond) and _remote_empty(stack)
    broad_gate_pass = (
        decision.get("status") == "pass"
        and decision.get("product_recommendation") == "DIAMOND_BC3"
    )
    remote_populated = not remote_empty
    fill_ok = fill.get("status") == "ok"
    hit_rate = None
    remote_join_status = None
    if remote_prov:
        hit_rate = remote_prov.get("hit_rate")
        remote_join_status = remote_prov.get("status")
        if remote_join_status == "incomplete_remote":
            remote_populated = False
    # External packaging complete once Pass + BC3-fill honesty + remote stratum
    # are populated. Family supporting remains optional for E (parallel).
    external_packaging_complete = bool(
        broad_gate_pass and fill_ok and remote_populated
    )

    return {
        "claim": "phase2_diamond_bc3_confirm",
        "workstream": "B",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "role": confirm.get("role"),
        "power_status": confirm.get("power_status"),
        "n_gap_queries": confirm.get("n_gap_queries"),
        "n_genomes_with_gap": confirm.get("n_genomes_with_gap"),
        "calibration_sha256": confirm.get("calibration_sha256"),
        "locked_threshold": confirm.get("locked_threshold"),
        "target_broad_precision": confirm.get("target_broad_precision"),
        "target_broad_coverage": confirm.get("target_broad_coverage"),
        "predictions_sha256": confirm.get("predictions_sha256"),
        "stitch_provenance": stitch_prov,
        "methods_present": sorted(methods.keys()),
        "DIAMOND_only": diamond,
        "DIAMOND_BC3": stack,
        "vs_DIAMOND_only": vs,
        "bc3_fill_stratum": fill,
        "remote_identity_supporting": {
            "DIAMOND_only_remote_le_35_broad": diamond_remote,
            "DIAMOND_BC3_remote_le_35_broad": stack_remote,
            "join_hit_rate": hit_rate,
            "join_status": remote_join_status,
            "note": (
                "Supporting only. Empty max_atlas_identity (no MMseqs hit) is "
                "excluded from remote_le_35 — not treated as 0.0. "
                "OK for broad-gate Pass without remote; remote required for "
                "external_packaging_complete."
            ),
        },
        "seal_completeness": {
            "broad_gate_pass": broad_gate_pass,
            "bc3_fill_stratum_reported": fill_ok,
            "remote_identity_populated": remote_populated,
            "remote_join_hit_rate": hit_rate,
            "external_packaging_complete": external_packaging_complete,
            "note": (
                "external_packaging_complete requires broad_gate_pass, "
                "bc3_fill_stratum_reported, and remote_identity_populated "
                "(via 68_join_remote_identity with no-hit≠0.0 + reseal). "
                "Family supporting is optional / parallel for Workstream E."
            ),
        },
        "family_is_supporting_only": confirm.get("family_is_supporting_only", True),
        "decision": {
            "status": decision.get("status"),
            "product_recommendation": decision.get("product_recommendation"),
            "rationale": decision.get("rationale"),
            "moe_arm_authorized": decision.get("moe_arm_authorized"),
        },
        "claim_boundary": (
            "Workstream B seals literal DIAMOND selective + BC3 on formal gaps. "
            "MoE is not authorized as the default gap filler (product). "
            "Complementary MoE niche characterization remains an open "
            "non-product research question — this seal does not mean MoE "
            "research is finished. Family labels remain supporting / parallel."
        ),
        "forbidden": [
            "entropy_gpu",
            "length_D1",
            "panel_expansion",
            "moe_pass_from_A",
            "all_def_fail_strengthened_until_family_complete",
            "moe_as_default_gap_filler",
        ],
    }


def render_md(pkg: dict) -> str:
    vs = pkg.get("vs_DIAMOND_only") or {}
    dec = pkg.get("decision") or {}
    fill = pkg.get("bc3_fill_stratum") or {}
    comp = pkg.get("seal_completeness") or {}
    lines = [
        "# Phase 2 DIAMOND_BC3 confirmation seal (Workstream B)",
        "",
        f"**Status:** `{dec.get('status')}`  ",
        f"**Product recommendation:** `{dec.get('product_recommendation')}`  ",
        f"**power_status:** `{pkg.get('power_status')}`  ",
        f"**calibration_sha256:** `{pkg.get('calibration_sha256')}`  ",
        f"**n_gap / genomes_with_gap:** {pkg.get('n_gap_queries')} / "
        f"{pkg.get('n_genomes_with_gap')}",
        "",
        "## Claim boundary",
        "",
        pkg.get("claim_boundary", ""),
        "",
        "## Broad precision–coverage (confirmatory)",
        "",
        "| method | broad prec | broad cov |",
        "|--------|-----------:|----------:|",
        f"| `DIAMOND_only` | {_fmt(vs.get('DIAMOND_only_broad_precision'))} | "
        f"{_fmt(vs.get('DIAMOND_only_broad_coverage'))} |",
        f"| `DIAMOND_BC3` | {_fmt(vs.get('DIAMOND_BC3_broad_precision'))} | "
        f"{_fmt(vs.get('DIAMOND_BC3_broad_coverage'))} |",
        "",
        f"coverage lift (BC3 − only): `{_fmt(vs.get('coverage_lift_bc3_minus_only'))}`  ",
        f"precision Δ (BC3 − only): `{_fmt(vs.get('precision_delta_bc3_minus_only'))}`",
        "",
        f"Targets: prec ≥ `{pkg.get('target_broad_precision')}` at "
        f"cov ≥ `{pkg.get('target_broad_coverage')}`",
        "",
        "## BC3-fill stratum (honesty)",
        "",
        f"- n_fill: `{fill.get('n_fill')}`  ",
        f"- n_correct: `{fill.get('n_correct')}`  ",
        f"- precision: `{_fmt(fill.get('precision'))}`  ",
        f"- source: `{fill.get('source')}`  ",
        "",
        fill.get("note") or "",
        "",
        "## Seal completeness",
        "",
        f"- broad_gate_pass: `{comp.get('broad_gate_pass')}`  ",
        f"- bc3_fill_stratum_reported: `{comp.get('bc3_fill_stratum_reported')}`  ",
        f"- remote_identity_populated: `{comp.get('remote_identity_populated')}`  ",
        f"- external_packaging_complete: `{comp.get('external_packaging_complete')}`  ",
        "",
        "## Decision rationale",
        "",
        dec.get("rationale") or "—",
        "",
        "## Remote-identity (supporting)",
        "",
        "See JSON `remote_identity_supporting`. Not a Pass/Fail gate.",
        "",
        "## Stitch policy",
        "",
        (pkg.get("stitch_provenance") or {}).get("policy")
        or "DIAMOND selective call when abstain=0; else BC3_aa on gap; else abstain",
        "",
    ]
    stats = (pkg.get("stitch_provenance") or {}).get("stats") or {}
    if stats:
        lines.extend([
            "### Stitch counts",
            "",
            f"- diamond_call: `{stats.get('n_stack_diamond_call')}`",
            f"- bc3_fill: `{stats.get('n_stack_bc3_fill')}`",
            f"- abstain: `{stats.get('n_stack_abstain')}`",
            f"- gap_missing_bc3: `{stats.get('n_gap_missing_bc3')}`",
            "",
        ])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--confirmation-json",
        type=Path,
        required=True,
        help="47 evaluate output (.json) on stitched DIAMOND+DIAMOND_BC3 preds",
    )
    p.add_argument(
        "--decision-json",
        type=Path,
        required=True,
        help="48 decision output (.json)",
    )
    p.add_argument(
        "--stitch-provenance",
        type=Path,
        default=None,
        help="Optional 65 stitch .provenance.json",
    )
    p.add_argument(
        "--stack-predictions",
        type=Path,
        default=None,
        help="Optional stitched TSV for row-level bc3_fill precision",
    )
    p.add_argument(
        "--remote-identity-provenance",
        type=Path,
        default=None,
        help="Optional 68 join .remote_identity.provenance.json (hit_rate)",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("phase0/reports/phase2_diamond_bc3_confirm.md"),
    )
    p.add_argument(
        "--team-reviews-copy",
        type=str,
        default="team_reviews/artifacts/phase2_diamond_bc3_confirm.md",
        help="Also copy md/json here (pass 'none' to skip)",
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    for path in (args.confirmation_json, args.decision_json):
        if not path.is_file():
            LOG.error("missing %s", path)
            return 1

    confirm = json.loads(args.confirmation_json.read_text())
    decision = json.loads(args.decision_json.read_text())
    stitch_prov = None
    if args.stitch_provenance and args.stitch_provenance.is_file():
        stitch_prov = json.loads(args.stitch_provenance.read_text())

    stack_rows = None
    if args.stack_predictions and args.stack_predictions.is_file():
        import csv
        with open(args.stack_predictions) as f:
            stack_rows = list(csv.DictReader(f, delimiter="\t"))

    remote_prov = None
    if args.remote_identity_provenance and args.remote_identity_provenance.is_file():
        remote_prov = json.loads(args.remote_identity_provenance.read_text())

    methods = confirm.get("methods") or {}
    if "DIAMOND_BC3" not in methods:
        LOG.error("confirmation JSON missing method DIAMOND_BC3 — run stitch+evaluate first")
        return 1
    if not any(k in methods for k in ("DIAMOND", "DIAMOND_only", "DIAMOND_blastp")):
        LOG.error("confirmation JSON missing DIAMOND_only baseline method")
        return 1

    pkg = build_package(
        confirm=confirm,
        decision=decision,
        stitch_prov=stitch_prov,
        stack_rows=stack_rows,
        remote_prov=remote_prov,
    )
    pkg["confirmation_eval_sha256"] = file_sha256(args.confirmation_json)
    pkg["decision_sha256"] = file_sha256(args.decision_json)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_md(pkg))
    args.output.with_suffix(".json").write_text(json.dumps(pkg, indent=2, sort_keys=True) + "\n")
    LOG.info(
        "wrote %s status=%s rec=%s bc3_fill_prec=%s",
        args.output,
        pkg["decision"]["status"],
        pkg["decision"]["product_recommendation"],
        (pkg.get("bc3_fill_stratum") or {}).get("precision"),
    )

    copy_raw = (args.team_reviews_copy or "").strip()
    if copy_raw and copy_raw.lower() not in {"none", "-", "skip"}:
        dest = Path(copy_raw)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(args.output, dest)
        shutil.copy2(args.output.with_suffix(".json"), dest.with_suffix(".json"))
        LOG.info("copied to %s", dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
