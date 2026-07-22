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


def build_package(
    *,
    confirm: dict,
    decision: dict,
    stitch_prov: dict | None,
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
        "remote_identity_supporting": {
            "DIAMOND_only_remote_le_35_broad": diamond_remote,
            "DIAMOND_BC3_remote_le_35_broad": stack_remote,
            "note": (
                "Supporting only. Empty/null when max_atlas_identity absent on "
                "DIAMOND rows (not a Fail)."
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
            "Does not reopen MoE-on-gaps. Does not authorize MoE product Pass. "
            "Family labels remain supporting / parallel hygiene."
        ),
        "forbidden": [
            "entropy_gpu",
            "length_D1",
            "panel_expansion",
            "moe_pass_from_A",
            "all_def_fail_strengthened_until_family_complete",
        ],
    }


def render_md(pkg: dict) -> str:
    vs = pkg.get("vs_DIAMOND_only") or {}
    dec = pkg.get("decision") or {}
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

    methods = confirm.get("methods") or {}
    if "DIAMOND_BC3" not in methods:
        LOG.error("confirmation JSON missing method DIAMOND_BC3 — run stitch+evaluate first")
        return 1
    if not any(k in methods for k in ("DIAMOND", "DIAMOND_only", "DIAMOND_blastp")):
        LOG.error("confirmation JSON missing DIAMOND_only baseline method")
        return 1

    pkg = build_package(confirm=confirm, decision=decision, stitch_prov=stitch_prov)
    pkg["confirmation_eval_sha256"] = file_sha256(args.confirmation_json)
    pkg["decision_sha256"] = file_sha256(args.decision_json)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_md(pkg))
    args.output.with_suffix(".json").write_text(json.dumps(pkg, indent=2, sort_keys=True) + "\n")
    LOG.info("wrote %s status=%s rec=%s", args.output, pkg["decision"]["status"],
             pkg["decision"]["product_recommendation"])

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
