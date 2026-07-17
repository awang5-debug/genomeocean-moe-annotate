#!/usr/bin/env python3
"""State-safe Phase 1C decision memo for G1/G2/G3 and RQ-D."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from lib.provenance import git_head_sha, utc_now  # noqa: E402

VALID = {"pass", "fail", "incomplete", "underpowered", "error"}


def _load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.is_file() else None


def decision_status(g1: dict | None, g2: dict | None) -> tuple[str, str]:
    """Return machine status and interpretation; incomplete states bind first."""
    if g1 is None or g2 is None:
        return "incomplete", "Missing required G1 or G2 sidecar"
    s1, s2 = g1.get("status"), g2.get("status")
    if s1 not in VALID or s2 not in VALID:
        return "incomplete", "Required sidecar lacks an explicit valid status"
    if s1 in {"incomplete", "error"} or s2 in {"incomplete", "error"}:
        return "incomplete", f"Required claim incomplete (G1={s1}, G2={s2})"
    if s1 == "underpowered" or s2 == "underpowered":
        return "underpowered", f"Required claim underpowered (G1={s1}, G2={s2})"
    if s1 == "pass":
        return "pass", (
            "G1 Pass (unexpected geometry rescue): science-lead review required; "
            "do not automatically scale P0-B"
        )
    if s2 == "pass":
        return "pass", (
            "G1 Fail / G2 Pass: routing supports development of a supervised "
            "MoE sidecar, but does not establish a retrieval sidecar"
        )
    return "fail", (
        "G1 Fail / G2 Fail: geometry did not rescue kNN and no residual sidecar "
        "lift was detected; prefer product reframing or a new representation arm"
    )


def sidecar_contract_error(g1: dict | None, g2: dict | None) -> str | None:
    """Reject stale or configuration-incompatible confirmatory sidecars."""
    if g1 is None or g2 is None:
        return None  # decision_status supplies the missing-sidecar message
    if g1.get("claim") != "G1" or g2.get("claim") != "G2":
        return "Required sidecar claim identity is invalid"
    if g1.get("split") != "leave_genus" or g1.get("identity") != "hard":
        return "G1 sidecar is not the locked leave_genus · hard configuration"
    if (
        g2.get("endpoint") != "broad"
        or g2.get("preprocessing") != "fold_fit_F2_F5_standardize_then_PCA20"
    ):
        return "G2 sidecar is not the locked broad fold-fit configuration"
    commits = (g1.get("code_commit", ""), g2.get("code_commit", ""))
    if not all(commits) or commits[0] != commits[1]:
        return "G1/G2 sidecars were not generated from the same code revision"
    panels = (
        g1.get("panel_fingerprint_sha256", ""),
        g2.get("panel_fingerprint_sha256", ""),
    )
    if not all(panels) or panels[0] != panels[1]:
        return "G1/G2 sidecars were not generated from the same metadata panel"
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--g1-json", type=Path,
                   default=Path("phase0/reports/geometry_retrieval_summary.json"))
    p.add_argument("--g2-json", type=Path,
                   default=Path("phase0/reports/probe_beyond_bc3.json"))
    p.add_argument("--g3-json", type=Path,
                   default=Path("phase0/reports/diamond_family_ceiling.json"))
    p.add_argument("--rd-json", type=Path,
                   default=Path("phase0/reports/geometry_umap_leiden.json"))
    p.add_argument("--pca-diagnostic-json", type=Path,
                   default=Path("phase0/reports/pca_confounder_diagnostics.json"))
    p.add_argument("--output", type=Path,
                   default=Path("phase0/reports/geometry_residual_decision.md"))
    args = p.parse_args(argv)

    g1, g2 = _load(args.g1_json), _load(args.g2_json)
    g3, rd = _load(args.g3_json), _load(args.rd_json)
    pca_diagnostic = _load(args.pca_diagnostic_json)
    contract_error = sidecar_contract_error(g1, g2)
    if contract_error:
        status, interpretation = "incomplete", contract_error
    else:
        status, interpretation = decision_status(g1, g2)
    if g1 is not None:
        expected_commit = g1.get("code_commit")
        expected_panel = g1.get("panel_fingerprint_sha256")
        for block, claim in (
            (g3, "G3"), (rd, "RQ-D_diagnostic"),
            (pca_diagnostic, "RQ-D_PCA_diagnostic"),
        ):
            if block is not None and (
                block.get("claim") != claim
                or block.get("code_commit") != expected_commit
                or block.get("panel_fingerprint_sha256") != expected_panel
            ):
                block["status"] = "incompatible"
    claim_rows = [
        ("G1 geometry", g1.get("status") if g1 else "missing",
         f"primary={g1.get('primary_focus')} n={g1.get('n_scored_primary_broad')}" if g1 else "—"),
        ("G2 residual", g2.get("status") if g2 else "missing",
         f"Δ={g2.get('delta_macro_f1')} CI=[{g2.get('ci_lo')}, {g2.get('ci_hi')}]" if g2 else "—"),
        ("G3 DIAMOND reference", g3.get("status") if g3 else "missing",
         f"shared n={g3.get('n_shared_queries')}" if g3 else "descriptive stage absent"),
        ("RQ-D diagnostic", rd.get("status") if rd else "missing",
         "not a Pass metric"),
        ("RQ-D PCA/confounder diagnostic",
         pca_diagnostic.get("status") if pca_diagnostic else "missing",
         "not a Pass metric"),
    ]
    lines = [
        "# Geometry / residual / sequence-reference decision (Phase 1C)",
        "",
        f"**Generated:** {utc_now()}",
        f"**code_commit:** `{git_head_sha(_HERE.parents[1]) or ''}`",
        "",
        "## Overarching goal",
        "",
        "Decide whether frozen GenomeOcean MoE routing should replace, sidecar, or "
        "cede BC3_aa under leave_genus · hard. Phase 0–1 already answered "
        "**replace = No**; missing Phase 1C outputs cannot reverse or soften that result.",
        "",
        "| claim | status | notes |",
        "|-------|--------|-------|",
    ]
    lines.extend(f"| {name} | **{state}** | {note} |" for name, state, note in claim_rows)
    lines.extend([
        "",
        f"## Overall status: **{status}**",
        "",
        interpretation + ".",
        "",
        "### Binding constraints",
        "",
        "- Missing, partial, or underpowered stages are never converted to Fail.",
        "- RQ-D cannot override G1/G2.",
        "- G3 is a sequence-search reference, not a ceiling or MoE gate.",
        "- This memo alone does not authorize P0-B.",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    args.output.with_suffix(".json").write_text(json.dumps({
        "status": status,
        "interpretation": interpretation,
        "g1_status": g1.get("status") if g1 else "missing",
        "g2_status": g2.get("status") if g2 else "missing",
        "g3_status": g3.get("status") if g3 else "missing",
        "rq_d_status": rd.get("status") if rd else "missing",
        "pca_diagnostic_status": (
            pca_diagnostic.get("status") if pca_diagnostic else "missing"
        ),
        "generated_utc": utc_now(),
        "code_commit": git_head_sha(_HERE.parents[1]) or "",
    }, indent=2) + "\n")
    print(f"wrote {args.output}")
    print(f"STATUS={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
