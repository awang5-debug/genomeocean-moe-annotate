#!/usr/bin/env python3
"""Workstream E — Phase 2 decision package (Pass + Fail + concordant + non-claims).

Assembles locked artifacts into one reviewer-facing package. Does not retune
thresholds, reopen MoE as default filler, or authorize DIAMOND_MoE_BC3.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

from lib.provenance import file_sha256, git_head_sha, utc_now  # noqa: E402

LOG = logging.getLogger("phase2_decision_package")

FORBIDDEN = [
    "moe_as_default_gap_filler",
    "DIAMOND_MoE_BC3",
    "moe_pass_from_A_or_concordant",
    "length_D1",
    "entropy_gpu",
    "panel_expansion_for_pass",
    "selling_broad_only_length_niches_after_concordant_null",
]


def _load(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    return json.loads(path.read_text())


def _product_block(seal: dict | None) -> dict:
    if not seal:
        return {"status": "missing", "product_recommendation": None}
    dec = seal.get("decision") or {}
    vs = seal.get("vs_DIAMOND_only") or {}
    comp = seal.get("seal_completeness") or {}
    fill = seal.get("bc3_fill_stratum") or {}
    return {
        "status": dec.get("status"),
        "product_recommendation": dec.get("product_recommendation"),
        "rationale": dec.get("rationale"),
        "calibration_sha256": seal.get("calibration_sha256"),
        "power_status": seal.get("power_status"),
        "DIAMOND_BC3_broad_precision": vs.get("DIAMOND_BC3_broad_precision"),
        "DIAMOND_BC3_broad_coverage": vs.get("DIAMOND_BC3_broad_coverage"),
        "DIAMOND_only_broad_precision": vs.get("DIAMOND_only_broad_precision"),
        "DIAMOND_only_broad_coverage": vs.get("DIAMOND_only_broad_coverage"),
        "bc3_fill_precision": fill.get("precision"),
        "bc3_fill_n": fill.get("n_fill"),
        "seal_completeness": comp,
        "external_packaging_complete": comp.get("external_packaging_complete"),
    }


def _moe_gap_block(sens: dict | None) -> dict:
    if not sens:
        return {"status": "missing", "strengthen_sealed_fail_allowed": False}
    defs = sens.get("definitions") or {}
    def_status = {
        k: {
            "status": (defs.get(k) or {}).get("status"),
            "beats_bc3": ((defs.get(k) or {}).get("gate") or {}).get("beats_bc3"),
            "n_evaluable": (defs.get(k) or {}).get("n_evaluable"),
        }
        for k in (
            "broad_mv_k10",
            "hit_at_10",
            "precision_at_10_ge_0.5",
            "family_mv_k10",
            "family_hit_at_10",
            "family_precision_at_10_ge_0.5",
            "family_mv_k10_on_broad_neighbors",
        )
        if k in defs
    }
    return {
        "status": sens.get("status"),
        "family_mode": sens.get("family_mode"),
        "incomplete_reasons": sens.get("incomplete_reasons") or [],
        "strengthen_sealed_fail_allowed": bool(
            sens.get("strengthen_sealed_fail_allowed")
        ),
        "claim_boundary": sens.get("claim_boundary"),
        "definitions": def_status,
        "moe_product_pass_authorized": False,
    }


def _concordant_block(dossier: dict | None) -> dict:
    if not dossier:
        return {"status": "missing", "product_pass_authorized": False}
    dec = dossier.get("decision") or {}
    sets = dossier.get("sets") or {}
    niches = dossier.get("niches") or {}
    hhc = dossier.get("help_harm_concordant_vs_comp_only") or {}
    j = dossier.get("jaccard") or {}
    n = dossier.get("n_concordant")
    if n is None:
        n = sets.get("n_concordant")
    n_genomes = dossier.get("n_genomes_concordant")
    if n_genomes is None:
        n_genomes = niches.get("q5_n_genomes_with_both")
    status = "ok" if n is not None else "incomplete"
    return {
        "status": status,
        "n_concordant": n,
        "n_genomes_concordant": n_genomes,
        "n_triple": sets.get("n_triple"),
        "n_broad_only_fragile": sets.get("n_broad_only_fragile"),
        "decision": dec.get("decision"),
        "power_floors_met": dossier.get("power_floors_met"),
        "niche_hypotheses_passed": dossier.get("niche_hypotheses_passed"),
        "niches_claimable": dossier.get("niches_claimable"),
        "jaccard_broad_vs_hit": j.get("broad_mv_k10_vs_hit_at_10"),
        "help_harm_concordant_vs_comp_only": {
            "n_concordant_help": hhc.get("n_concordant_help", n),
            "n_comp_only_broad_harm": hhc.get("n_comp_only_broad_harm"),
            "harm_to_help_ratio": hhc.get("harm_to_help_ratio"),
        },
        "remote_rescue_slice": dossier.get("remote_rescue_slice"),
        "r_family_concordant": dossier.get("r_family_concordant"),
        "product_pass_authorized": False,
        "pursue_entropy_weighted_arm": False,
        "help_harm_note": (
            "Concordant help vs Comp-only harm; MoE remains non-product."
        ),
        "refresh_note": dossier.get("refresh_note") or (
            "Post-family refresh unlocks Q2 multidomain when Pfam labels exist."
        ),
    }


def build_package(
    *,
    seal: dict | None,
    gap_sensitivity: dict | None,
    concordant: dict | None,
    inputs: dict,
) -> dict:
    product = _product_block(seal)
    moe_gap = _moe_gap_block(gap_sensitivity)
    conc = _concordant_block(concordant)

    product_ok = (
        product.get("status") == "pass"
        and product.get("product_recommendation") == "DIAMOND_BC3"
    )
    packaging = bool(product.get("external_packaging_complete"))
    a_complete = moe_gap.get("status") == "ok"
    a_strengthened = bool(moe_gap.get("strengthen_sealed_fail_allowed"))

    return {
        "claim": "phase2_decision_package",
        "workstream": "E",
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]),
        "inputs": inputs,
        "product": product,
        "moe_gap_arm": moe_gap,
        "concordant_complementarity": conc,
        "moe_value_status": {
            "sealed_concordant_null": conc.get("decision"),
            "n_concordant": conc.get("n_concordant"),
            "n_genomes_concordant": conc.get("n_genomes_concordant"),
            "help_harm": conc.get("help_harm_concordant_vs_comp_only"),
            "strengthen_sealed_fail_allowed": a_strengthened,
            "moe_gap_sensitivity_status": moe_gap.get("status"),
            "product_pass_authorized": False,
            "note": (
                "MoE value = non-product complementarity characterization. "
                "Post-family dossier refresh re-asks Q2 multidomain and remote "
                "rescue slice; never authorizes MoE as default gap filler."
            ),
        },
        "summary": {
            "product_stack": "DIAMOND_BC3" if product_ok else None,
            "product_pass": product_ok,
            "external_packaging_complete": packaging,
            "moe_gap_fail_complete": a_complete and a_strengthened,
            "moe_gap_status": moe_gap.get("status"),
            "strengthen_sealed_fail_allowed": a_strengthened,
            "concordant_decision": conc.get("decision"),
            "n_concordant": conc.get("n_concordant"),
            "moe_as_default_gap_filler": False,
            "moe_product_pass_authorized": False,
        },
        "non_claims": [
            "MoE is not the default gap filler.",
            "MoE-on-gaps Fail is supporting under completed A defs; incomplete family does not authorize Pass.",
            "Concordant rescues do not authorize product Pass or DIAMOND_MoE_BC3.",
            "Broad-only length / niche stories after concordant null are not claimable.",
            "Hidden / protein-LM arms are out of scope unless a new tip authorizes them.",
        ],
        "forbidden": FORBIDDEN,
        "claim_boundary": (
            "Workstream E packages locked Phase 2 product + MoE science status. "
            "Product = DIAMOND_BC3 on confirmation when B Pass holds. "
            "MoE remains closed as default gap filler; complementarity dossier is "
            "non-product. Does not expand the panel or reopen D1 / entropy GPU."
        ),
    }


def render_md(pkg: dict) -> str:
    s = pkg.get("summary") or {}
    p = pkg.get("product") or {}
    m = pkg.get("moe_gap_arm") or {}
    c = pkg.get("concordant_complementarity") or {}
    lines = [
        "# Phase 2 decision package (Workstream E)",
        "",
        f"**Product stack:** `{s.get('product_stack')}`  ",
        f"**Product Pass:** `{s.get('product_pass')}`  ",
        f"**external_packaging_complete:** `{s.get('external_packaging_complete')}`  ",
        f"**MoE default gap filler:** `{s.get('moe_as_default_gap_filler')}`  ",
        f"**MoE product Pass authorized:** `{s.get('moe_product_pass_authorized')}`",
        "",
        "## Claim boundary",
        "",
        pkg.get("claim_boundary", ""),
        "",
        "## Product (Workstream B)",
        "",
        f"- status / recommendation: `{p.get('status')}` / `{p.get('product_recommendation')}`  ",
        f"- DIAMOND_BC3 broad prec/cov: `{p.get('DIAMOND_BC3_broad_precision')}` / "
        f"`{p.get('DIAMOND_BC3_broad_coverage')}`  ",
        f"- DIAMOND_only broad prec/cov: `{p.get('DIAMOND_only_broad_precision')}` / "
        f"`{p.get('DIAMOND_only_broad_coverage')}`  ",
        f"- BC3-fill precision (n): `{p.get('bc3_fill_precision')}` (`{p.get('bc3_fill_n')}`)  ",
        f"- calibration_sha256: `{p.get('calibration_sha256')}`",
        "",
        "## MoE-on-gaps (Workstream A)",
        "",
        f"- sensitivity status: `{m.get('status')}`  ",
        f"- family_mode: `{m.get('family_mode')}`  ",
        f"- strengthen_sealed_fail_allowed: `{m.get('strengthen_sealed_fail_allowed')}`  ",
        f"- incomplete_reasons: `{m.get('incomplete_reasons')}`",
        "",
        "## Concordant complementarity (non-product)",
        "",
        f"- n_concordant / genomes: `{c.get('n_concordant')}` / `{c.get('n_genomes_concordant')}`  ",
        f"- decision: `{c.get('decision')}`  ",
        f"- Jaccard broad vs hit: `{c.get('jaccard_broad_vs_hit')}`  ",
        f"- help/harm (concordant vs Comp-only): `{c.get('help_harm_concordant_vs_comp_only')}`  ",
        f"- power_floors_met / niches_claimable: `{c.get('power_floors_met')}` / "
        f"`{c.get('niches_claimable')}`  ",
        f"- product_pass_authorized: `{c.get('product_pass_authorized')}`",
        "",
        "## MoE value status (non-product)",
        "",
    ]
    mv = pkg.get("moe_value_status") or {}
    lines.extend([
        f"- sealed concordant decision: `{mv.get('sealed_concordant_null')}`  ",
        f"- n_concordant: `{mv.get('n_concordant')}`  ",
        f"- strengthen_sealed_fail_allowed: `{mv.get('strengthen_sealed_fail_allowed')}`  ",
        f"- MoE-gap sensitivity status: `{mv.get('moe_gap_sensitivity_status')}`  ",
        f"- note: {mv.get('note', '')}",
        "",
        "## Non-claims",
        "",
    ])
    for nc in pkg.get("non_claims") or []:
        lines.append(f"- {nc}")
    lines.extend(["", "## Forbidden", ""])
    for fb in pkg.get("forbidden") or []:
        lines.append(f"- `{fb}`")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--seal-json",
        type=Path,
        default=Path("team_reviews/artifacts/phase2_diamond_bc3_confirm.json"),
    )
    p.add_argument(
        "--gap-sensitivity-json",
        type=Path,
        default=Path("team_reviews/artifacts/gap_metric_sensitivity.json"),
    )
    p.add_argument(
        "--concordant-json",
        type=Path,
        default=Path("team_reviews/artifacts/moe_concordant_rescue_dossier.json"),
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("phase0/reports/phase2_decision_package.md"),
    )
    p.add_argument(
        "--team-reviews-copy",
        type=Path,
        default=Path("team_reviews/artifacts/phase2_decision_package.md"),
    )
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    seal = _load(args.seal_json)
    sens = _load(args.gap_sensitivity_json)
    conc = _load(args.concordant_json)
    if seal is None:
        LOG.error("missing seal JSON %s", args.seal_json)
        return 1

    inputs = {
        "seal_json": str(args.seal_json),
        "seal_sha256": file_sha256(args.seal_json) if args.seal_json.is_file() else None,
        "gap_sensitivity_json": str(args.gap_sensitivity_json),
        "gap_sensitivity_sha256": (
            file_sha256(args.gap_sensitivity_json)
            if args.gap_sensitivity_json.is_file() else None
        ),
        "concordant_json": str(args.concordant_json),
        "concordant_sha256": (
            file_sha256(args.concordant_json)
            if args.concordant_json.is_file() else None
        ),
    }
    pkg = build_package(
        seal=seal, gap_sensitivity=sens, concordant=conc, inputs=inputs,
    )
    md = render_md(pkg)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(md + "\n")
    args.output.with_suffix(".json").write_text(
        json.dumps(pkg, indent=2, sort_keys=True) + "\n"
    )
    if args.team_reviews_copy and str(args.team_reviews_copy) != "none":
        args.team_reviews_copy.parent.mkdir(parents=True, exist_ok=True)
        args.team_reviews_copy.write_text(md + "\n")
        args.team_reviews_copy.with_suffix(".json").write_text(
            json.dumps(pkg, indent=2, sort_keys=True) + "\n"
        )
    LOG.info(
        "wrote %s product_pass=%s packaging=%s moe_gap=%s",
        args.output,
        pkg["summary"]["product_pass"],
        pkg["summary"]["external_packaging_complete"],
        pkg["summary"]["moe_gap_status"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
